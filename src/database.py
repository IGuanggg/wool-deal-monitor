#!/usr/bin/env python3
"""
母婴试用装 & 好价监控系统 - SQLite 数据库管理模块
"""

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional


DEFAULT_GLOBAL_SETTINGS = [
    ("image_server_host", "127.0.0.1", "图片服务器主机地址"),
    ("image_server_port", "18080", "图片服务器端口"),
    ("server_port", "18080", "后端服务监听端口"),
    # 线报聚合数据源
    ("xianbao_enabled", "true", "是否启用线报酷开放 API 数据源"),
    ("xianbao_base_url", "https://new.xianbao.fun", "线报酷 API 基础域名"),
    ("custom_rss_urls", "", "自定义 RSS/Atom 订阅源（每行一个 URL）"),
    # 线报屋（hxm5.com）推送数据源：站点对大陆机房 IP 丢包，需经中转
    ("hxm5_enabled", "true", "是否启用线报屋推送数据源"),
    ("hxm5_base_url", "http://103.79.118.103:15900", "线报屋 API 中转地址"),
    ("hxm5_search_pages", "1", "线报屋每个关键词抓取页数（1-5）"),
    # 钉钉通知
    ("dingtalk_webhook", "", "全局钉钉机器人 Webhook URL"),
    ("dingtalk_secret", "", "全局钉钉机器人加签密钥 (SEC...)"),
    # Bark 通知 (iPhone)
    ("bark_enabled", "true", "全局启用 Bark 推送"),
    ("bark_url", "", "Bark 推送 Key 或完整 URL（支持逗号分隔多设备）"),
    ("bark_group", "母婴试用羊毛", "Bark 消息分组名称"),
    ("bark_level", "timeSensitive", "Bark 推送级别 (active/timeSensitive/passive)"),
    ("bark_sound", "", "Bark 自定义提示音（留空默认）"),
    # 公众号推送（方式一：免开发 WxPusher / PushPlus）
    ("wxpusher_app_token", "", "全局 WxPusher AppToken"),
    ("wxpusher_uid", "", "全局 WxPusher UID（支持逗号分隔多个）"),
    ("pushplus_enabled", "false", "启用 PushPlus 微信公众号推送"),
    ("pushplus_token", "", "PushPlus Token"),
    # 公众号推送（方式二：自有微信公众号官方模板消息）
    ("wechat_mp_enabled", "false", "启用自有微信公众号模板消息"),
    ("wechat_mp_appid", "", "微信公众号 AppID"),
    ("wechat_mp_secret", "", "微信公众号 AppSecret"),
    ("wechat_mp_template_id", "", "微信公众号模板消息 ID"),
    ("wechat_mp_openids", "", "公众号接收人 OpenID（多个用逗号分隔）"),
    ("wechat_mp_data_template", "", "公众号模板字段自定义 JSON（留空使用智能默认）"),
    ("wechat_mp_mini_appid", "", "公众号卡片关联跳转小程序 AppID（可选）"),
    ("wechat_mp_mini_page", "", "公众号卡片关联跳转小程序页面路径（可选）"),
    # 飞书群自定义机器人（卡片 markdown，支持加粗/链接/按钮）
    ("feishu_enabled", "false", "启用飞书群机器人推送"),
    ("feishu_webhook", "", "飞书自定义机器人 Webhook URL"),
    ("feishu_secret", "", "飞书机器人签名密钥（开启签名校验时填）"),
    ("feishu_app_id", "", "飞书应用 AppID（走应用机器人直发时填）"),
    ("feishu_app_secret", "", "飞书应用 AppSecret"),
    ("feishu_chat_id", "", "飞书接收会话 chat_id（oc_ 开头）"),
    # 小程序推送（官方订阅消息 + 小程序云函数/后端 Webhook）
    ("wx_mini_enabled", "false", "启用微信小程序官方订阅消息"),
    ("wx_mini_appid", "", "微信小程序 AppID"),
    ("wx_mini_secret", "", "微信小程序 AppSecret"),
    ("wx_mini_template_id", "", "微信小程序一次性/长期订阅模板 ID"),
    ("wx_mini_openids", "", "小程序接收用户 OpenID（多个用逗号分隔）"),
    ("wx_mini_page", "pages/index/index", "点击订阅卡片跳转的小程序页面路径"),
    ("wx_mini_data_template", "", "小程序订阅消息 data 字段模板 JSON"),
    ("custom_webhook_enabled", "false", "启用自定义小程序后端/云函数 Webhook 回调"),
    ("custom_webhook_url", "", "小程序后端/云函数接收好价数据的 HTTP POST 地址"),
    ("custom_webhook_secret", "", "自定义 Webhook HMAC 签名密钥（可选）"),
    # 自购高佣返利转链配置
    ("rebate_enabled", "false", "启用抓取好价自动转为个人返利链接"),
    ("rebate_skip_smzdm", "true", "跳过什么值得买转链（保留值得买原链接看凑单，专注转链线报源）"),
    ("tbk_app_key", "", "淘宝联盟开放平台 AppKey（官方直连，免费零抽成）"),
    ("tbk_app_secret", "", "淘宝联盟开放平台 AppSecret"),
    ("tbk_site_id", "", "淘宝联盟备案网站 ID（PID 中间段）"),
    ("tbk_adzone_id", "", "淘宝联盟推广位 ID（PID 最后一段，留空自动从 PID 推导）"),
    ("zhetaoke_appkey", "", "折淘客开放平台 AppKey（支持淘宝/京东聚合转链）"),
    ("zhetaoke_sid", "", "折淘客淘宝授权账户 SID"),
    ("dingdanxia_apikey", "", "订单侠开放平台 ApiKey（支持淘宝/京东/拼多多万能转链）"),
    ("tb_pid", "", "淘宝联盟三段式推广位 PID (mm_xxx_xxx_xxx)"),
    ("tb_relation_id", "", "淘宝联盟渠道关系 ID（可选）"),
    ("jd_union_id", "", "京东联盟数字 UnionID（供折淘客/订单侠免审转链）"),
    ("jd_union_position_id", "", "京东联盟推广位 ID（可选）"),
    ("pdd_pid", "", "拼多多多多进宝推广位 PID（可选）"),
    ("jd_union_app_key", "", "京东联盟官方开放平台 AppKey（官方直连零抽成）"),
    ("jd_union_app_secret", "", "京东联盟官方开放平台 AppSecret"),
    ("jd_union_site_id", "", "京东联盟备案网站/APP ID (siteId)"),
    ("jd_union_sub_union_id", "", "京东联盟自定义 subUnionId（可选）"),
    ("custom_rebate_api_url", "", "自定义万能转链 API 地址（可选）"),
    ("custom_rebate_api_token", "", "自定义转链 API Bearer Token（可选）"),
    ("custom_rebate_body_template", "", "自定义转链 JSON 请求体模板（可选）"),
]


class DatabaseManager:
    def __init__(self, db_path: str = "smzdm_monitor.db"):
        self.db_path = db_path
        self.init_database()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15, check_same_thread=False)
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_database(self):
        """初始化数据库，创建所有必要的表与增量迁移列"""
        db_dir = os.path.dirname(os.path.abspath(self.db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            cursor = conn.cursor()

            # 监控方案表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS monitor_schemes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT,
                    is_active BOOLEAN DEFAULT 1,
                    refresh_interval INTEGER DEFAULT 90,
                    dingtalk_webhook TEXT,
                    dingtalk_secret TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            self._ensure_columns(cursor, "monitor_schemes", {
                "category": "TEXT DEFAULT 'custom'",
                "wechat_enabled": "BOOLEAN DEFAULT 0",
                "wechat_account_id": "TEXT DEFAULT ''",
                "wechat_targets": "TEXT DEFAULT ''",
                "wxpusher_enabled": "BOOLEAN DEFAULT 1",
                "wxpusher_app_token": "TEXT DEFAULT ''",
                "wxpusher_uid": "TEXT DEFAULT ''",
                "bark_enabled": "BOOLEAN DEFAULT 1",
                "bark_url": "TEXT DEFAULT ''",
                "feishu_enabled": "BOOLEAN DEFAULT 1",
                "feishu_webhook": "TEXT DEFAULT ''",
                "feishu_chat_id": "TEXT DEFAULT ''",
                "mp_enabled": "BOOLEAN DEFAULT 1",
                "mini_enabled": "BOOLEAN DEFAULT 1",
            })

            # 关键词表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS keywords (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scheme_id INTEGER NOT NULL,
                    keyword TEXT NOT NULL,
                    category_id TEXT DEFAULT '',
                    brand_id TEXT DEFAULT '',
                    mall_id TEXT DEFAULT '',
                    order_type TEXT DEFAULT 'time',
                    price_min REAL DEFAULT 0,
                    price_max REAL DEFAULT 999999,
                    is_active BOOLEAN DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (scheme_id) REFERENCES monitor_schemes (id) ON DELETE CASCADE
                )
            ''')
            self._ensure_columns(cursor, "keywords", {
                "source_scope": "TEXT DEFAULT 'all'",
                "must_contain": "TEXT DEFAULT ''",
                "exclude_words": "TEXT DEFAULT ''",
                "allow_unknown_price": "BOOLEAN DEFAULT 1",
                "initialized": "BOOLEAN DEFAULT 0",
            })

            # 商品历史记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS product_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scheme_id INTEGER NOT NULL,
                    keyword_id INTEGER NOT NULL,
                    article_id TEXT NOT NULL,
                    article_title TEXT NOT NULL,
                    article_price TEXT,
                    article_mall TEXT,
                    article_url TEXT,
                    article_date TEXT,
                    raw_data TEXT,
                    is_notified BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (scheme_id) REFERENCES monitor_schemes (id) ON DELETE CASCADE,
                    FOREIGN KEY (keyword_id) REFERENCES keywords (id) ON DELETE CASCADE,
                    UNIQUE(article_id, keyword_id)
                )
            ''')
            self._ensure_columns(cursor, "product_history", {
                "source": "TEXT DEFAULT 'smzdm'",
                "rebate_converted": "BOOLEAN DEFAULT 0",
                "rebate_info": "TEXT DEFAULT ''",
            })

            # 通知记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS notification_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scheme_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    notification_type TEXT DEFAULT 'dingtalk',
                    status TEXT DEFAULT 'pending',
                    error_message TEXT,
                    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (scheme_id) REFERENCES monitor_schemes (id) ON DELETE CASCADE,
                    FOREIGN KEY (product_id) REFERENCES product_history (id) ON DELETE CASCADE
                )
            ''')

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS notification_outbox (
                    product_id INTEGER NOT NULL REFERENCES product_history(id) ON DELETE CASCADE,
                    channel TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_attempt INTEGER NOT NULL DEFAULT 0,
                    expires_at INTEGER NOT NULL,
                    PRIMARY KEY(product_id, channel)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS source_crawl_health (
                    scheme_id INTEGER NOT NULL REFERENCES monitor_schemes(id) ON DELETE CASCADE,
                    source TEXT NOT NULL,
                    last_attempt_at TEXT DEFAULT '',
                    last_success_at TEXT DEFAULT '',
                    last_error_at TEXT DEFAULT '',
                    last_status TEXT NOT NULL DEFAULT 'never',
                    last_item_count INTEGER NOT NULL DEFAULT 0,
                    consecutive_failures INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT DEFAULT '',
                    PRIMARY KEY(scheme_id, source)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS keyword_source_baselines (
                    keyword_id INTEGER NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
                    source TEXT NOT NULL,
                    initialized_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(keyword_id, source)
                )
            """)

            # 全局配置表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS global_settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT NOT NULL UNIQUE,
                    value TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            cursor.executemany('''
                INSERT OR IGNORE INTO global_settings (key, value, description)
                VALUES (?, ?, ?)
            ''', DEFAULT_GLOBAL_SETTINGS)

            # 创建索引
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_keywords_scheme ON keywords(scheme_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_scheme ON product_history(scheme_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_keyword ON product_history(keyword_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_history_article ON product_history(article_id)")

            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_product_channel ON notification_logs(product_id, notification_type)")
            if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
                conn.execute("""
                    UPDATE keywords SET exclude_words='成人|老人|宠物|狗用|猫用|整箱|囤货|6包|8包'
                    WHERE exclude_words='成人|老人|宠物|狗|猫|整箱|囤货|6包|8包'
                    AND keyword IN ('纸尿裤 试用', '拉拉裤 试用')
                    AND scheme_id IN (SELECT id FROM monitor_schemes WHERE category='baby_trial'
                                      AND name='🍼 纸尿裤/拉拉裤试用车')
                """)
                conn.execute("""
                    UPDATE keywords SET exclude_words='宠物|狗用|猫用|老人|成人'
                    WHERE exclude_words='宠物|狗|猫|老人|成人' AND keyword='婴儿隔尿垫 试用'
                    AND scheme_id IN (SELECT id FROM monitor_schemes WHERE category='baby_trial'
                                      AND name='🥛 奶粉新客礼 & 孕产喂养试用')
                """)
                conn.execute("PRAGMA user_version=1")
            conn.commit()

    def _ensure_columns(self, cursor: sqlite3.Cursor, table: str, columns: Dict[str, str]) -> None:
        cursor.execute(f"PRAGMA table_info({table})")
        existing = {row[1] for row in cursor.fetchall()}
        for name, definition in columns.items():
            if name not in existing:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    # 监控方案管理
    def create_scheme(
        self,
        name: str,
        description: str = "",
        refresh_interval: int = 90,
        category: str = "custom",
        dingtalk_webhook: str = "",
        dingtalk_secret: str = "",
        wechat_enabled: bool = False,
        wechat_account_id: str = "",
        wechat_targets: str = "",
        wxpusher_enabled: bool = True,
        wxpusher_app_token: str = "",
        wxpusher_uid: str = "",
        bark_enabled: bool = True,
        bark_url: str = "",
        feishu_enabled: bool = True,
        feishu_webhook: str = "",
        feishu_chat_id: str = "",
        mp_enabled: bool = True,
        mini_enabled: bool = True,
    ) -> int:
        """创建监控方案"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO monitor_schemes (
                    name, description, refresh_interval, category, dingtalk_webhook, dingtalk_secret,
                    wechat_enabled, wechat_account_id, wechat_targets,
                    wxpusher_enabled, wxpusher_app_token, wxpusher_uid,
                    bark_enabled, bark_url, feishu_enabled, feishu_webhook, feishu_chat_id,
                    mp_enabled, mini_enabled
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                name, description, refresh_interval, category or "custom", dingtalk_webhook, dingtalk_secret,
                int(bool(wechat_enabled)), wechat_account_id, wechat_targets,
                int(bool(wxpusher_enabled)), wxpusher_app_token, wxpusher_uid,
                int(bool(bark_enabled)), bark_url,
                int(bool(feishu_enabled)), feishu_webhook, feishu_chat_id,
                int(bool(mp_enabled)), int(bool(mini_enabled)),
            ))
            return cursor.lastrowid

    def get_schemes(self) -> List[Dict]:
        """获取所有监控方案"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM monitor_schemes ORDER BY id ASC")
            return [dict(row) for row in cursor.fetchall()]

    def get_scheme(self, scheme_id: int) -> Optional[Dict]:
        """获取单个监控方案"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM monitor_schemes WHERE id = ?", (scheme_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def update_scheme(self, scheme_id: int, **kwargs) -> bool:
        """更新监控方案"""
        if not kwargs:
            return False

        _ALLOWED_SCHEME_COLUMNS = {
            "name", "description", "category", "is_active", "refresh_interval",
            "dingtalk_webhook", "dingtalk_secret",
            "wechat_enabled", "wechat_account_id", "wechat_targets",
            "wxpusher_enabled", "wxpusher_app_token", "wxpusher_uid",
            "bark_enabled", "bark_url",
            "feishu_enabled", "feishu_webhook", "feishu_chat_id",
            "mp_enabled", "mini_enabled",
            "updated_at",
        }
        for key in kwargs:
            if key not in _ALLOWED_SCHEME_COLUMNS:
                raise ValueError(f"Invalid column name: {key}")

        kwargs["updated_at"] = datetime.now().isoformat()

        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [scheme_id]

        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(f"UPDATE monitor_schemes SET {set_clause} WHERE id = ?", values)
            return cursor.rowcount > 0

    def delete_scheme(self, scheme_id: int) -> bool:
        """删除监控方案"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM monitor_schemes WHERE id = ?", (scheme_id,))
            return cursor.rowcount > 0

    # 关键词管理
    def add_keyword(self, scheme_id: int, keyword: str, **kwargs) -> int:
        """添加关键词"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO keywords (
                    scheme_id, keyword, category_id, brand_id, mall_id,
                    order_type, price_min, price_max,
                    source_scope, must_contain, exclude_words, allow_unknown_price
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                scheme_id,
                keyword,
                kwargs.get("category_id", ""),
                kwargs.get("brand_id", ""),
                kwargs.get("mall_id", ""),
                kwargs.get("order_type", "time"),
                kwargs.get("price_min", 0),
                kwargs.get("price_max", 999999),
                kwargs.get("source_scope", "all") or "all",
                kwargs.get("must_contain", "") or "",
                kwargs.get("exclude_words", "") or "",
                int(bool(kwargs.get("allow_unknown_price", True))),
            ))
            return cursor.lastrowid

    def get_keywords(self, scheme_id: int) -> List[Dict]:
        """获取方案的所有启用关键词"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM keywords WHERE scheme_id = ? AND is_active = 1", (scheme_id,))
            return [dict(row) for row in cursor.fetchall()]

    def update_keyword(self, keyword_id: int, **kwargs) -> bool:
        """更新关键词"""
        if not kwargs:
            return False

        _ALLOWED_KEYWORD_COLUMNS = {
            "keyword", "category_id", "brand_id", "mall_id",
            "order_type", "price_min", "price_max", "is_active",
            "source_scope", "must_contain", "exclude_words", "allow_unknown_price",
            "initialized",
        }
        for key in kwargs:
            if key not in _ALLOWED_KEYWORD_COLUMNS:
                raise ValueError(f"Invalid column name: {key}")

        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [keyword_id]

        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(f"UPDATE keywords SET {set_clause} WHERE id = ?", values)
            return cursor.rowcount > 0

    def delete_keyword(self, keyword_id: int) -> bool:
        """软删除关键词"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE keywords SET is_active = 0 WHERE id = ?", (keyword_id,))
            return cursor.rowcount > 0

    # 预设导入
    def import_presets(
        self,
        presets: List[Dict[str, Any]],
        preset_keys: Optional[List[str]] = None,
        category: Optional[str] = None,
    ) -> List[int]:
        """导入多品类预设方案，已存在的同名方案自动跳过。"""
        existing_names = {s["name"] for s in self.get_schemes()}
        created_ids: List[int] = []
        for preset in presets:
            if category and preset.get("category") != category:
                continue
            if preset_keys and preset.get("key") not in preset_keys:
                continue
            if preset["name"] in existing_names:
                continue
            scheme_id = self.create_scheme(
                name=preset["name"],
                description=preset.get("description", ""),
                refresh_interval=preset.get("refresh_interval", 90),
                category=preset.get("category", "custom"),
            )
            for kw in preset.get("keywords", []):
                self.add_keyword(
                    scheme_id=scheme_id,
                    keyword=kw["keyword"],
                    price_min=kw.get("price_min", 0),
                    price_max=kw.get("price_max", 9.9),
                    source_scope=kw.get("source_scope", "all"),
                    must_contain=kw.get("must_contain", ""),
                    exclude_words=kw.get("exclude_words", ""),
                    allow_unknown_price=kw.get("allow_unknown_price", True),
                )
            created_ids.append(scheme_id)
        return created_ids

    # 商品历史记录管理
    def has_scheme_product_seen(self, scheme_id: int, article_id: str) -> bool:
        """同一方案下跨关键词去重（例如同一条线报同时命中两个母婴词只推一次）。"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM product_history WHERE scheme_id = ? AND article_id = ? LIMIT 1",
                (scheme_id, article_id),
            )
            return cursor.fetchone() is not None

    def add_product(self, scheme_id: int, keyword_id: int, product_data: Dict, channels=()) -> Optional[int]:
        """添加商品记录（同一方案内同一 article_id 不重复入库推送）"""
        article_id = str(product_data.get("article_id", "")).strip()
        if not article_id:
            return None
        try:
            with self.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if conn.execute(
                    "SELECT 1 FROM product_history WHERE scheme_id=? AND article_id=?",
                    (scheme_id, article_id),
                ).fetchone():
                    return None
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR IGNORE INTO product_history
                    (scheme_id, keyword_id, article_id, article_title, article_price,
                     article_mall, article_url, article_date, source, raw_data)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    scheme_id,
                    keyword_id,
                    article_id,
                    product_data.get("article_title", ""),
                    product_data.get("article_price", ""),
                    product_data.get("article_mall", ""),
                    product_data.get("article_url", ""),
                    product_data.get("article_format_date", ""),
                    product_data.get("source", "smzdm"),
                    json.dumps(product_data, ensure_ascii=False),
                ))
                if not cursor.rowcount:
                    return None
                product_id = cursor.lastrowid
                expires_at = int(time.time()) + 3600
                conn.executemany(
                    "INSERT INTO notification_outbox(product_id, channel, expires_at) VALUES (?, ?, ?)",
                    [(product_id, channel, expires_at) for channel in channels],
                )
                return product_id
        except sqlite3.IntegrityError:
            return None

    def due_deliveries(self, scheme_id: int) -> List[Dict]:
        now = int(time.time())
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("""
                INSERT INTO notification_logs(scheme_id, product_id, notification_type, status, error_message)
                SELECT p.scheme_id, q.product_id, q.channel, 'failed', '超过一小时补发时限'
                FROM notification_outbox q JOIN product_history p ON p.id=q.product_id
                WHERE p.scheme_id=? AND q.expires_at<=? AND q.next_attempt<=?
            """, (scheme_id, now, now))
            conn.execute("""
                DELETE FROM notification_outbox WHERE expires_at<=? AND next_attempt<=?
                AND product_id IN (SELECT id FROM product_history WHERE scheme_id=?)
            """, (now, now, scheme_id))
            return [dict(row) for row in conn.execute("""
                SELECT q.*, p.raw_data FROM notification_outbox q
                JOIN product_history p ON p.id=q.product_id
                WHERE p.scheme_id=? AND q.next_attempt<=? AND q.expires_at>?
                ORDER BY q.next_attempt, q.product_id, q.channel LIMIT 200
            """, (scheme_id, now, now))]

    def claim_delivery(self, job: Dict) -> bool:
        now = int(time.time())
        with self.connect() as conn:
            return conn.execute("""
                UPDATE notification_outbox SET attempts=attempts+1, next_attempt=?
                WHERE product_id=? AND channel=? AND attempts=? AND next_attempt<=? AND expires_at>?
            """, (now + 300, job["product_id"], job["channel"], job["attempts"], now, now)).rowcount == 1

    def finish_delivery(self, scheme_id: int, job: Dict, status: str, error: str = "") -> None:
        attempt = job["attempts"] + 1
        key = (job["product_id"], job["channel"], attempt)
        with self.connect() as conn:
            if status == "failed":
                delay = min(600, 30 * 2 ** min(attempt - 1, 5))
                changed = conn.execute("""
                    UPDATE notification_outbox SET next_attempt=MIN(?, expires_at)
                    WHERE product_id=? AND channel=? AND attempts=?
                """, (int(time.time()) + delay, *key)).rowcount
            else:
                changed = conn.execute("""
                    DELETE FROM notification_outbox WHERE product_id=? AND channel=? AND attempts=?
                """, key).rowcount
            if changed:
                conn.execute("""
                    INSERT INTO notification_logs(scheme_id, product_id, notification_type, status, error_message)
                    VALUES (?, ?, ?, ?, ?)
                """, (scheme_id, job["product_id"], job["channel"], status, error))
                if status == "success":
                    conn.execute("UPDATE product_history SET is_notified=1 WHERE id=?", (job["product_id"],))

    def get_recent_products(self, scheme_id: int, limit: int = 50) -> List[Dict]:
        """获取最近的商品记录"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT p.*, k.keyword
                FROM product_history p
                JOIN keywords k ON p.keyword_id = k.id
                WHERE p.scheme_id = ?
                ORDER BY p.created_at DESC
                LIMIT ?
            ''', (scheme_id, limit))
            products = []
            for row in cursor.fetchall():
                item = dict(row)
                try:
                    raw = json.loads(item.get("raw_data") or "{}")
                except (ValueError, TypeError):
                    raw = {}
                if isinstance(raw, dict):
                    for key in ("rebate_url", "rebate_tpwd", "source_article_url"):
                        item[key] = raw.get(key) or ""
                products.append(item)
            return products

    def get_product(self, product_id: int) -> Optional[Dict]:
        """获取单条历史商品记录"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM product_history WHERE id = ?", (product_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def has_keyword_history(self, keyword_id: int) -> bool:
        """检查关键词是否已有商品历史。"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM product_history WHERE keyword_id = ? LIMIT 1", (keyword_id,))
            return cursor.fetchone() is not None

    def mark_as_notified(self, product_id: int) -> bool:
        """标记商品已通知"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE product_history SET is_notified = 1 WHERE id = ?", (product_id,))
            return cursor.rowcount > 0

    def update_product_rebate(
        self,
        product_id: int,
        final_url: str,
        rebate_converted: bool,
        rebate_info: str = "",
        updated_raw_data: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """更新商品的个人返利链接及佣金摘要，使 Web 面板点击商品也直接走个人返利。"""
        with self.connect() as conn:
            cursor = conn.cursor()
            if updated_raw_data is not None:
                cursor.execute(
                    """
                    UPDATE product_history
                    SET article_url = ?, rebate_converted = ?, rebate_info = ?, raw_data = ?
                    WHERE id = ?
                    """,
                    (
                        final_url,
                        int(bool(rebate_converted)),
                        rebate_info,
                        json.dumps(updated_raw_data, ensure_ascii=False),
                        product_id,
                    ),
                )
            else:
                cursor.execute(
                    """
                    UPDATE product_history
                    SET article_url = ?, rebate_converted = ?, rebate_info = ?
                    WHERE id = ?
                    """,
                    (final_url, int(bool(rebate_converted)), rebate_info, product_id),
                )
            return cursor.rowcount > 0

    # 通知记录管理
    def add_notification_log(
        self,
        scheme_id: int,
        product_id: int,
        notification_type: str = "dingtalk",
        status: str = "success",
        error_message: str = "",
    ) -> int:
        """添加通知记录"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO notification_logs (scheme_id, product_id, notification_type, status, error_message)
                VALUES (?, ?, ?, ?, ?)
            ''', (scheme_id, product_id, notification_type, status, error_message))
            return cursor.lastrowid

    def get_notification_stats(self, scheme_id: int) -> Dict:
        """获取今日通知统计"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success,
                    SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed
                FROM notification_logs
                WHERE scheme_id = ? AND DATE(sent_at, 'localtime') = DATE('now', 'localtime')
            ''', (scheme_id,))
            row = cursor.fetchone()
            return {
                "total": row[0] or 0,
                "success": row[1] or 0,
                "failed": row[2] or 0,
            }

    def get_recent_notification_logs(self, scheme_id: int, limit: int = 30) -> List[Dict]:
        """获取方案最近的通知推送记录（含渠道类型、状态、错误信息及关联商品标题）"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
                SELECT
                    l.id,
                    l.scheme_id,
                    l.product_id,
                    l.notification_type,
                    l.status,
                    l.error_message,
                    l.sent_at,
                    EXISTS(SELECT 1 FROM notification_outbox q
                           WHERE q.product_id=l.product_id AND q.channel=l.notification_type
                           AND q.expires_at>strftime('%s','now') AND l.id=(
                               SELECT MAX(last.id) FROM notification_logs last
                               WHERE last.product_id=l.product_id AND last.notification_type=l.notification_type
                           )) AS awaiting_retry,
                    p.article_title,
                    p.article_price,
                    p.article_url,
                    p.rebate_converted
                FROM notification_logs l
                LEFT JOIN product_history p ON l.product_id = p.id
                WHERE l.scheme_id = ?
                ORDER BY l.sent_at DESC, l.id DESC
                LIMIT ?
            ''', (scheme_id, limit))
            return [dict(row) for row in cursor.fetchall()]

    # 数据源抓取健康度 & 分源首轮基线管理
    def record_source_crawl(
        self,
        scheme_id: int,
        source: str,
        ok: bool,
        item_count: int = 0,
        error: str = "",
    ) -> None:
        """记录方案内单个数据源的一次抓取结果：区分有数据(ok)、空结果(empty)与失败(error)。"""
        now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        src = (source or "smzdm").strip().lower()
        clean_err = (error or "").strip()[:240]
        with self.connect() as conn:
            row = conn.execute(
                "SELECT last_success_at, last_error_at, consecutive_failures FROM source_crawl_health WHERE scheme_id=? AND source=?",
                (scheme_id, src),
            ).fetchone()
            prev_success = row[0] if row else ""
            prev_err_at = row[1] if row else ""
            prev_fails = int(row[2] or 0) if row else 0

            if ok:
                status = "ok" if item_count > 0 else "empty"
                last_success = now_iso
                last_error_at = prev_err_at
                fails = 0
                err_text = ""
            else:
                status = "error"
                last_success = prev_success
                last_error_at = now_iso
                fails = prev_fails + 1
                err_text = clean_err or "抓取失败"

            conn.execute(
                """
                INSERT INTO source_crawl_health (
                    scheme_id, source, last_attempt_at, last_success_at, last_error_at,
                    last_status, last_item_count, consecutive_failures, last_error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(scheme_id, source) DO UPDATE SET
                    last_attempt_at = excluded.last_attempt_at,
                    last_success_at = excluded.last_success_at,
                    last_error_at = excluded.last_error_at,
                    last_status = excluded.last_status,
                    last_item_count = excluded.last_item_count,
                    consecutive_failures = excluded.consecutive_failures,
                    last_error = excluded.last_error
                """,
                (scheme_id, src, now_iso, last_success, last_error_at, status, int(item_count), fails, err_text),
            )

    def get_source_health(
        self,
        scheme_id: int,
        expected_sources: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """返回方案下各数据源的健康状态（含从未成功/尚未抓取的期望来源）。"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM source_crawl_health WHERE scheme_id=?",
                (scheme_id,),
            ).fetchall()
            by_source = {row["source"]: dict(row) for row in rows}

        order = list(expected_sources or [])
        for src in by_source:
            if src not in order:
                order.append(src)
        if not order:
            order = ["smzdm", "hxm5", "xianbao"]

        result: List[Dict[str, Any]] = []
        for src in order:
            if src in by_source:
                item = by_source[src]
                item["never_succeeded"] = not bool(item.get("last_success_at"))
                result.append(item)
            else:
                result.append({
                    "scheme_id": scheme_id,
                    "source": src,
                    "last_attempt_at": "",
                    "last_success_at": "",
                    "last_error_at": "",
                    "last_status": "never",
                    "last_item_count": 0,
                    "consecutive_failures": 0,
                    "last_error": "",
                    "never_succeeded": True,
                })
        return result

    def get_initialized_sources(self, keyword_id: int) -> set:
        """获取该关键词已建立首轮基线的来源集合。"""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT source FROM keyword_source_baselines WHERE keyword_id=?",
                (keyword_id,),
            ).fetchall()
            return {row[0] for row in rows}

    def has_any_source_baseline(self, keyword_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM keyword_source_baselines WHERE keyword_id=? LIMIT 1",
                (keyword_id,),
            ).fetchone()
            return row is not None

    def mark_source_initialized(self, keyword_id: int, source: str) -> None:
        src = (source or "smzdm").strip().lower()
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO keyword_source_baselines (keyword_id, source) VALUES (?, ?)",
                (keyword_id, src),
            )

    # 系统配置管理
    def get_config(self, config_key: str) -> Optional[str]:
        """获取系统配置（支持环境变量覆盖）"""
        env_override = os.getenv(f"MONITOR_{config_key.upper()}")
        if env_override is not None and env_override != "":
            return env_override

        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM global_settings WHERE key = ?", (config_key,))
            row = cursor.fetchone()
            if row:
                return row[0]
            return None

    def set_config(self, config_key: str, config_value: str, description: str = "") -> bool:
        """设置系统配置"""
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO global_settings (key, value, description, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    description = CASE
                        WHEN excluded.description = '' THEN global_settings.description
                        ELSE excluded.description
                    END,
                    updated_at = excluded.updated_at
            ''', (config_key, config_value, description, datetime.now().isoformat()))
            return cursor.rowcount > 0

    def get_global_settings(self) -> Dict[str, Dict[str, str]]:
        """获取所有全局配置"""
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT key, value, description, updated_at FROM global_settings ORDER BY key")
            return {row["key"]: dict(row) for row in cursor.fetchall()}

    def update_global_settings(self, settings: Dict[str, Any]) -> None:
        """批量更新全局配置（只更新传入的键，保留未传键的原值）"""
        desc_map = {k: desc for k, _, desc in DEFAULT_GLOBAL_SETTINGS}
        for key, value in settings.items():
            if value is None:
                continue
            if isinstance(value, bool):
                str_val = "true" if value else "false"
            else:
                str_val = str(value)
            self.set_config(key, str_val, desc_map.get(key, ""))

    def get_image_server_config(self) -> Dict[str, Any]:
        """获取图片服务器配置"""
        host = self.get_config("image_server_host") or "localhost"
        port = self.get_config("image_server_port") or "18080"
        return {
            "host": host,
            "port": int(port),
        }

    def checkpoint_wal(self) -> None:
        """优雅关闭前将 SQLite WAL 日志完整合并落盘，防止容器更新重建时丢失最近写入的数据。"""
        try:
            with self.connect() as conn:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
