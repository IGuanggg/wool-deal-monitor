#!/usr/bin/env python3
"""
个人单密码门禁认证 & 容器升级防数据丢失备份模块
功能：
1. 单密码访问控制（无账号名，默认密码 adminadmin，PBKDF2-HMAC-SHA256 持久化存储 + 防爆破限流）
2. SQLite 在线原子热备份 (sqlite3.backup API，容器每次升级/重启前自动快照，自动轮转保留)
3. 全量方案 + 关键词 + 推送通道配置的 JSON 导出与无损合并/覆盖导入
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .database import DatabaseManager

logger = logging.getLogger(__name__)

DEFAULT_PASSWORD = "adminadmin"
TOKEN_TTL_SECONDS = 90 * 24 * 3600  # 个人设备记住登录 90 天
_SAFE_FILENAME_RE = re.compile(r"^backup_[a-z0-9_]+_\d{8}_\d{6}\.db$")


class SinglePasswordAuth:
    """轻量个人单密码认证管理器（密码与签名密钥均持久化在 SQLite 中，更新容器不丢失）。"""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self._failed_attempts: Dict[str, List[float]] = {}
        self._ensure_initialized()

    @staticmethod
    def _hash_password(password: str, salt_hex: Optional[str] = None) -> str:
        salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return f"pbkdf2_sha256${salt.hex()}${dk.hex()}"

    @staticmethod
    def _verify_hash(password: str, stored: str) -> bool:
        try:
            algo, salt_hex, hash_hex = stored.split("$", 2)
            if algo != "pbkdf2_sha256":
                return False
            expected = SinglePasswordAuth._hash_password(password, salt_hex)
            return hmac.compare_digest(expected, stored)
        except Exception:
            return False

    def _ensure_initialized(self) -> None:
        force_reset = os.getenv("FORCE_RESET_PASSWORD", "").strip()
        if force_reset:
            self.set_password(force_reset)
            logger.warning("已根据环境变量 FORCE_RESET_PASSWORD 重置访问密码")
            return

        existing_hash = self.db.get_config("access_password_hash")
        if not existing_hash:
            init_pwd = os.getenv("ACCESS_PASSWORD", "").strip() or DEFAULT_PASSWORD
            self.db.set_config(
                "access_password_hash",
                self._hash_password(init_pwd),
                "Web 管理后台单密码哈希",
            )
            self.db.set_config(
                "is_default_password",
                "true" if init_pwd == DEFAULT_PASSWORD else "false",
                "是否仍在使用默认密码 adminadmin",
            )

        if not self.db.get_config("auth_signing_secret"):
            self.db.set_config(
                "auth_signing_secret",
                secrets.token_hex(32),
                "登录会话令牌签名密钥",
            )

    def is_using_default_password(self) -> bool:
        return (self.db.get_config("is_default_password") or "false").lower() == "true"

    def check_rate_limit(self, client_ip: str) -> Tuple[bool, int]:
        """限制单 IP 每 60 秒最多输错 8 次密码，防止公网端口扫描爆破。"""
        now = time.time()
        history = [ts for ts in self._failed_attempts.get(client_ip, []) if now - ts < 60]
        self._failed_attempts[client_ip] = history
        if len(history) >= 8:
            wait = max(1, int(60 - (now - history[0])))
            return False, wait
        return True, 0

    def record_failure(self, client_ip: str) -> None:
        now = time.time()
        history = [ts for ts in self._failed_attempts.get(client_ip, []) if now - ts < 60]
        history.append(now)
        self._failed_attempts[client_ip] = history

    def clear_failures(self, client_ip: str) -> None:
        self._failed_attempts.pop(client_ip, None)

    def verify_password(self, password: str) -> bool:
        stored = self.db.get_config("access_password_hash") or ""
        if not stored:
            self._ensure_initialized()
            stored = self.db.get_config("access_password_hash") or ""
        return self._verify_hash(password or "", stored)

    def issue_token(self) -> str:
        secret = (self.db.get_config("auth_signing_secret") or "").encode("utf-8")
        issued_at = str(int(time.time()))
        nonce = secrets.token_hex(8)
        payload = f"{issued_at}.{nonce}"
        sig = hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def verify_token(self, token: str) -> bool:
        if not token or token.count(".") != 2:
            return False
        secret_str = self.db.get_config("auth_signing_secret") or ""
        if not secret_str:
            return False
        try:
            issued_str, nonce, sig = token.split(".", 2)
            issued_at = int(issued_str)
            if time.time() - issued_at > TOKEN_TTL_SECONDS or issued_at > time.time() + 300:
                return False
            payload = f"{issued_str}.{nonce}"
            expected_sig = hmac.new(
                secret_str.encode("utf-8"),
                payload.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(sig, expected_sig)
        except Exception:
            return False

    def set_password(self, new_password: str) -> str:
        """更新访问密码并轮换签名密钥（旧登录会话自动失效），返回新令牌。"""
        clean = (new_password or "").strip()
        if len(clean) < 4:
            raise ValueError("新密码长度至少需要 4 个字符")
        self.db.set_config("access_password_hash", self._hash_password(clean), "Web 管理后台单密码哈希")
        self.db.set_config(
            "is_default_password",
            "true" if clean == DEFAULT_PASSWORD else "false",
            "是否仍在使用默认密码 adminadmin",
        )
        self.db.set_config("auth_signing_secret", secrets.token_hex(32), "登录会话令牌签名密钥")
        return self.issue_token()


class DataBackupManager:
    """防数据丢失备份管理器：SQLite 在线热备 + 全量 JSON 导出导入。"""

    INTERNAL_SETTING_KEYS = {"access_password_hash", "auth_signing_secret", "is_default_password"}

    def __init__(self, db: DatabaseManager, data_dir: Path) -> None:
        self.db = db
        self.data_dir = data_dir
        self.backup_dir = data_dir / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def create_sqlite_snapshot(self, reason: str = "manual", max_keep: int = 12) -> Optional[Dict[str, Any]]:
        """使用 SQLite 官方在线 backup API 创建一致性快照（WAL 运行中也可安全热备）。"""
        src_path = Path(self.db.db_path)
        if not src_path.exists() or src_path.stat().st_size == 0:
            return None

        safe_reason = re.sub(r"[^a-z0-9_]", "", reason.lower()) or "manual"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"backup_{safe_reason}_{ts}.db"
        dst_path = self.backup_dir / filename
        # 防止同一秒连续点击覆盖
        if dst_path.exists():
            filename = f"backup_{safe_reason}_{ts}_{secrets.token_hex(2)}.db"
            dst_path = self.backup_dir / filename

        src_conn = sqlite3.connect(str(src_path), timeout=15)
        dst_conn = sqlite3.connect(str(dst_path), timeout=15)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        self._prune_old_snapshots(prefix=f"backup_{safe_reason}_", max_keep=max_keep)
        stat = dst_path.stat()
        logger.info("已生成数据库安全快照: %s (%d bytes)", filename, stat.st_size)
        return {
            "filename": filename,
            "size_bytes": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        }

    def _prune_old_snapshots(self, prefix: str, max_keep: int = 12) -> None:
        files = sorted(
            [p for p in self.backup_dir.glob(f"{prefix}*.db") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_file in files[max_keep:]:
            try:
                old_file.unlink()
            except OSError:
                pass

    def list_snapshots(self) -> List[Dict[str, Any]]:
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        items: List[Dict[str, Any]] = []
        for f in sorted(self.backup_dir.glob("backup_*.db"), key=lambda p: p.stat().st_mtime, reverse=True):
            if not f.is_file():
                continue
            st = f.stat()
            items.append({
                "filename": f.name,
                "size_bytes": st.st_size,
                "created_at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })
        return items

    def resolve_snapshot_path(self, filename: str) -> Path:
        name = Path(filename).name
        if not name.startswith("backup_") or not name.endswith(".db") or ".." in filename:
            raise ValueError("非法的备份文件名")
        target = (self.backup_dir / name).resolve()
        if target.parent != self.backup_dir.resolve() or not target.exists():
            raise FileNotFoundError("备份文件不存在")
        return target

    def restore_sqlite_snapshot(self, filename: str) -> None:
        """恢复指定 SQLite 快照（恢复前先自动生成一份 pre_restore 保护备份）。"""
        snap_path = self.resolve_snapshot_path(filename)
        # 恢复前先保存当前状态，防止误点
        self.create_sqlite_snapshot(reason="prerestore", max_keep=5)

        # 校验快照本身是合法的 SQLite 库
        check_conn = sqlite3.connect(str(snap_path))
        try:
            res = check_conn.execute("PRAGMA integrity_check").fetchone()
            if not res or res[0] != "ok":
                raise ValueError("快照文件完整性校验未通过")
        finally:
            check_conn.close()

        # 保留当前密码与签名密钥，避免恢复早期快照把密码冲掉导致掉线
        current_pwd_hash = self.db.get_config("access_password_hash")
        current_is_default = self.db.get_config("is_default_password")
        current_secret = self.db.get_config("auth_signing_secret")

        src_conn = sqlite3.connect(str(snap_path), timeout=15)
        dst_conn = sqlite3.connect(str(self.db.db_path), timeout=15)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        # 确保恢复后的旧快照也补齐最新表结构列
        self.db.init_database()
        if current_pwd_hash:
            self.db.set_config("access_password_hash", current_pwd_hash)
        if current_is_default:
            self.db.set_config("is_default_password", current_is_default)
        if current_secret:
            self.db.set_config("auth_signing_secret", current_secret)

    def export_full_json(self) -> Dict[str, Any]:
        """导出全部监控方案、关键词过滤规则及推送通道配置（不含内部密码哈希）。"""
        raw_settings = self.db.get_global_settings()
        export_settings = {
            k: v.get("value", "")
            for k, v in raw_settings.items()
            if k not in self.INTERNAL_SETTING_KEYS
        }

        schemes_out: List[Dict[str, Any]] = []
        for s in self.db.get_schemes():
            kws = self.db.get_keywords(s["id"])
            clean_kws = [
                {
                    "keyword": kw["keyword"],
                    "source_scope": kw.get("source_scope", "all"),
                    "order_type": kw.get("order_type", "time"),
                    "price_min": kw.get("price_min", 0),
                    "price_max": kw.get("price_max", 999999),
                    "must_contain": kw.get("must_contain", ""),
                    "exclude_words": kw.get("exclude_words", ""),
                    "allow_unknown_price": bool(kw.get("allow_unknown_price", True)),
                    "category_id": kw.get("category_id", ""),
                    "brand_id": kw.get("brand_id", ""),
                    "mall_id": kw.get("mall_id", ""),
                }
                for kw in kws
            ]
            schemes_out.append({
                "name": s["name"],
                "description": s.get("description", ""),
                "category": s.get("category", "custom"),
                "is_active": bool(s.get("is_active", True)),
                "refresh_interval": s.get("refresh_interval", 90),
                "dingtalk_webhook": s.get("dingtalk_webhook", ""),
                "dingtalk_secret": s.get("dingtalk_secret", ""),
                "wxpusher_enabled": bool(s.get("wxpusher_enabled", True)),
                "wxpusher_app_token": s.get("wxpusher_app_token", ""),
                "wxpusher_uid": s.get("wxpusher_uid", ""),
                "bark_enabled": bool(s.get("bark_enabled", True)),
                "bark_url": s.get("bark_url", ""),
                "mp_enabled": bool(s.get("mp_enabled", True)),
                "mini_enabled": bool(s.get("mini_enabled", True)),
                "wechat_enabled": bool(s.get("wechat_enabled", False)),
                "wechat_targets": s.get("wechat_targets", ""),
                "wechat_account_id": s.get("wechat_account_id", ""),
                "feishu_enabled": bool(s.get("feishu_enabled", True)),
                "feishu_webhook": s.get("feishu_webhook", ""),
                "feishu_chat_id": s.get("feishu_chat_id", ""),
                "keywords": clean_kws,
            })

        return {
            "app": "wool-deal-monitor",
            "schema_version": "2.2.0",
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "global_settings": export_settings,
            "schemes": schemes_out,
        }

    def import_full_json(self, bundle: Dict[str, Any], mode: str = "merge") -> Dict[str, int]:
        """
        导入 JSON 备份包：
        - mode='merge'（默认无损合并）：更新非空全局配置，新增本地不存在的方案，已存在同名方案则补充缺失关键词。
        - mode='replace'（全量覆盖）：先自动生成一份 pre_import 快照，清空旧方案后完整还原备份包。
        """
        if not isinstance(bundle, dict) or "schemes" not in bundle:
            raise ValueError("无效的备份 JSON 格式（缺少 schemes 字段）")

        self.create_sqlite_snapshot(reason="preimport", max_keep=8)

        # 1. 恢复全局设置
        incoming_settings = bundle.get("global_settings") or {}
        if isinstance(incoming_settings, dict):
            safe_updates = {}
            for k, v in incoming_settings.items():
                if k in self.INTERNAL_SETTING_KEYS:
                    continue
                if mode == "merge" and (v is None or str(v).strip() == ""):
                    continue
                safe_updates[k] = v
            if safe_updates:
                self.db.update_global_settings(safe_updates)

        # 2. 恢复方案与关键词
        if mode == "replace":
            for old_scheme in self.db.get_schemes():
                self.db.delete_scheme(old_scheme["id"])

        existing_map = {s["name"]: s for s in self.db.get_schemes()}
        imported_schemes = 0
        imported_keywords = 0

        for item in bundle.get("schemes", []):
            if not isinstance(item, dict) or not item.get("name"):
                continue
            name = str(item["name"]).strip()
            if name in existing_map:
                scheme_id = existing_map[name]["id"]
                existing_kw_set = {k["keyword"] for k in self.db.get_keywords(scheme_id)}
            else:
                scheme_id = self.db.create_scheme(
                    name=name,
                    description=item.get("description", ""),
                    refresh_interval=int(item.get("refresh_interval", 90)),
                    category=item.get("category", "custom"),
                    dingtalk_webhook=item.get("dingtalk_webhook", ""),
                    dingtalk_secret=item.get("dingtalk_secret", ""),
                    wxpusher_enabled=bool(item.get("wxpusher_enabled", True)),
                    wxpusher_app_token=item.get("wxpusher_app_token", ""),
                    wxpusher_uid=item.get("wxpusher_uid", ""),
                    bark_enabled=bool(item.get("bark_enabled", True)),
                    bark_url=item.get("bark_url", ""),
                    wechat_enabled=bool(item.get("wechat_enabled", False)),
                    wechat_targets=item.get("wechat_targets", ""),
                    wechat_account_id=item.get("wechat_account_id", ""),
                    feishu_enabled=bool(item.get("feishu_enabled", True)),
                    feishu_webhook=item.get("feishu_webhook", ""),
                    feishu_chat_id=item.get("feishu_chat_id", ""),
                    mp_enabled=bool(item.get("mp_enabled", True)),
                    mini_enabled=bool(item.get("mini_enabled", True)),
                )
                if not item.get("is_active", True):
                    self.db.update_scheme(scheme_id, is_active=0)
                existing_kw_set = set()
                imported_schemes += 1

            for kw in item.get("keywords", []):
                kw_str = str(kw.get("keyword", "")).strip()
                if not kw_str or kw_str in existing_kw_set:
                    continue
                self.db.add_keyword(
                    scheme_id=scheme_id,
                    keyword=kw_str,
                    category_id=kw.get("category_id", ""),
                    brand_id=kw.get("brand_id", ""),
                    mall_id=kw.get("mall_id", ""),
                    order_type=kw.get("order_type", "time"),
                    price_min=float(kw.get("price_min", 0)),
                    price_max=float(kw.get("price_max", 999999)),
                    source_scope=kw.get("source_scope", "all"),
                    must_contain=kw.get("must_contain", ""),
                    exclude_words=kw.get("exclude_words", ""),
                    allow_unknown_price=bool(kw.get("allow_unknown_price", True)),
                )
                existing_kw_set.add(kw_str)
                imported_keywords += 1

        return {
            "imported_schemes": imported_schemes,
            "imported_keywords": imported_keywords,
        }
