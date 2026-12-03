#!/usr/bin/env python3
"""FastAPI server for the multi-category wool & deal monitor (Docker-ready)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import runtime
from .database import DatabaseManager
from .dingtalk_notifier import DingTalkNotifier
from .monitor import SMZDMMonitor
from .network_utils import detect_public_ipv4, is_private_or_loopback_host
from .notifiers_ext import (
    BarkNotifier,
    CustomWebhookNotifier,
    PushPlusNotifier,
    WeChatCloudAPINotifier,
)
from .presets import DEAL_PRESETS, PRESET_CATEGORIES
from .wechat_bridge_manager import WeChatBridgeManager
from .wxpusher_notifier import WxPusherNotifier

logger = logging.getLogger(__name__)

db = DatabaseManager(str(runtime.get_database_path()))
notifier = DingTalkNotifier()
monitor = SMZDMMonitor(str(runtime.get_database_path()), notifier=notifier)
wechat_bridge = WeChatBridgeManager()
monitor_task: Optional[asyncio.Task] = None
auto_start_task: Optional[asyncio.Task] = None
monitor_start_lock = asyncio.Lock()
auto_start_monitor = os.getenv("AUTO_START_MONITOR", "true").lower() == "true"
allow_public_api = os.getenv("SMZDM_ALLOW_PUBLIC_API", "true").lower() in {"1", "true", "yes"}
admin_api_token = os.getenv("ADMIN_API_TOKEN", "").strip()


class SchemeCreate(BaseModel):
    name: str
    description: str = ""
    category: str = "custom"
    keyword: str = ""
    refresh_interval: int = 90
    dingtalk_webhook: str = ""
    dingtalk_secret: str = ""
    wechat_enabled: bool = False
    wechat_account_id: str = ""
    wechat_targets: str = ""
    wxpusher_enabled: bool = True
    wxpusher_app_token: str = ""
    wxpusher_uid: str = ""
    bark_enabled: bool = True
    bark_url: str = ""
    mp_enabled: bool = True
    mini_enabled: bool = True


class SchemeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    refresh_interval: Optional[int] = None
    dingtalk_webhook: Optional[str] = None
    dingtalk_secret: Optional[str] = None
    wechat_enabled: Optional[bool] = None
    wechat_account_id: Optional[str] = None
    wechat_targets: Optional[str] = None
    wxpusher_enabled: Optional[bool] = None
    wxpusher_app_token: Optional[str] = None
    wxpusher_uid: Optional[str] = None
    bark_enabled: Optional[bool] = None
    bark_url: Optional[str] = None
    mp_enabled: Optional[bool] = None
    mini_enabled: Optional[bool] = None
    is_active: Optional[bool] = None


class KeywordCreate(BaseModel):
    keyword: str
    category_id: str = ""
    brand_id: str = ""
    mall_id: str = ""
    order_type: str = "time"
    price_min: float = 0
    price_max: float = 999999
    source_scope: str = "all"
    must_contain: str = ""
    exclude_words: str = ""
    allow_unknown_price: bool = True


class KeywordUpdate(BaseModel):
    keyword: Optional[str] = None
    category_id: Optional[str] = None
    brand_id: Optional[str] = None
    mall_id: Optional[str] = None
    order_type: Optional[str] = None
    price_min: Optional[float] = None
    price_max: Optional[float] = None
    source_scope: Optional[str] = None
    must_contain: Optional[str] = None
    exclude_words: Optional[str] = None
    allow_unknown_price: Optional[bool] = None
    is_active: Optional[bool] = None


class PresetImportRequest(BaseModel):
    preset_keys: Optional[List[str]] = None
    category: Optional[str] = None


class TestWebhookRequest(BaseModel):
    webhook_url: str
    secret: str = ""


class TestBarkRequest(BaseModel):
    bark_url: str
    group: str = "好价羊毛监控"
    level: str = "timeSensitive"
    sound: str = ""


class TestWxPusherRequest(BaseModel):
    app_token: str
    uid: str


class TestPushPlusRequest(BaseModel):
    token: str


class TestWeChatMPRequest(BaseModel):
    appid: str
    secret: str
    template_id: str
    openids: str
    data_template: str = ""
    mini_appid: str = ""
    mini_page: str = ""


class TestWxMiniRequest(BaseModel):
    appid: str
    secret: str
    template_id: str
    openids: str
    page: str = "pages/index/index"
    data_template: str = ""


class TestCustomWebhookRequest(BaseModel):
    webhook_url: str
    secret: str = ""


class TestWeChatRequest(BaseModel):
    account_id: str = ""
    conversation_id: str = ""
    targets: str = ""
    text: str = "好价羊毛监控微信测试消息"
    media_url: str = ""
    media_path: str = ""


class ConversationRemarkUpdate(BaseModel):
    remark: str = ""


class ServerPortUpdate(BaseModel):
    port: int = Field(ge=1, le=65535)


def _seed_initial_presets_if_needed() -> None:
    """首次空库启动时自动写入默认分类预设（默认导入 baby_trial 母婴试用方案）。"""
    init_cat = os.getenv("INIT_PRESET_CATEGORY", "baby_trial").strip().lower()
    if init_cat in {"none", "false", "0", "off"}:
        return
    if db.get_schemes():
        return
    if init_cat == "all":
        created = db.import_presets(DEAL_PRESETS)
    else:
        created = db.import_presets(DEAL_PRESETS, category=init_cat)
    if created:
        logger.info("首次启动已自动预置 %s 个默认监控方案 (分类=%s)", len(created), init_cat)


def _setting_value(settings: dict, key: str, default: str = "") -> str:
    value = settings.get(key, {})
    if isinstance(value, dict):
        return str(value.get("value") or default)
    return default


def configure_image_server_defaults() -> None:
    settings = db.get_global_settings()
    current_port = _setting_value(settings, "image_server_port", str(runtime.get_server_port()))

    updates = {}
    env_host = os.getenv("SMZDM_IMAGE_SERVER_HOST", "").strip()
    env_port = os.getenv("SMZDM_IMAGE_SERVER_PORT", "").strip()

    if env_host:
        updates["image_server_host"] = env_host
    else:
        allow_lookup = os.getenv("AUTO_DETECT_PUBLIC_IP", "false").lower() in {"1", "true", "yes"}
        if allow_lookup:
            detected_ip = detect_public_ipv4(timeout=1.0)
            if detected_ip:
                updates["image_server_host"] = detected_ip

    if env_port:
        updates["image_server_port"] = env_port
    elif current_port != str(runtime.get_server_port()):
        updates["image_server_port"] = str(runtime.get_server_port())

    if updates:
        db.update_global_settings(updates)
        logger.info("Image server settings updated: %s", updates)


async def _ensure_monitor_started() -> bool:
    global monitor_task
    async with monitor_start_lock:
        if monitor_task and monitor_task.done():
            try:
                monitor_task.result()
            except asyncio.CancelledError:
                pass
            except Exception:
                logger.exception("Monitor task stopped unexpectedly")
            monitor_task = None
            monitor.running = False

        if monitor.running and monitor_task and not monitor_task.done():
            return True

        active_schemes = [
            scheme for scheme in db.get_schemes()
            if scheme["is_active"] and db.get_keywords(scheme["id"])
        ]
        if not active_schemes:
            monitor.running = False
            return False

        monitor_task = asyncio.create_task(monitor.start_monitoring(), name="wool-monitor")
        logger.info("监控任务已排队启动，共 %s 个启用方案", len(active_schemes))
        return True


async def _auto_start_monitor_later() -> None:
    delay = float(os.getenv("SMZDM_AUTO_START_DELAY", "2"))
    if delay > 0:
        await asyncio.sleep(delay)
    await _ensure_monitor_started()


async def _stop_monitor_task() -> None:
    global monitor_task
    if monitor.running:
        await monitor.stop_monitoring()
    if monitor_task and not monitor_task.done():
        monitor_task.cancel()
        await asyncio.gather(monitor_task, return_exceptions=True)
    monitor_task = None


async def _stop_scheme_task(scheme_id: int) -> None:
    task = monitor.tasks.pop(scheme_id, None)
    if task and not task.done():
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _sync_scheme_monitor_state(scheme_id: int, update_data: dict) -> None:
    if "is_active" in update_data:
        if update_data["is_active"]:
            if monitor.running and monitor_task and not monitor_task.done():
                if scheme_id not in monitor.tasks and db.get_keywords(scheme_id):
                    await monitor.restart_scheme(scheme_id)
            else:
                await _ensure_monitor_started()
        else:
            await _stop_scheme_task(scheme_id)
            if monitor.running and not monitor.tasks:
                await _stop_monitor_task()
        return

    if monitor.running and scheme_id in monitor.tasks:
        await monitor.restart_scheme(scheme_id)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global auto_start_task
    runtime.ensure_runtime_dirs()
    _seed_initial_presets_if_needed()
    configure_image_server_defaults()
    await wechat_bridge.start()
    logger.info("好价羊毛监控 Web 服务已启动: %s", runtime.get_server_base_url())
    if auto_start_monitor:
        auto_start_task = asyncio.create_task(_auto_start_monitor_later(), name="wool-monitor-auto-start")
    try:
        yield
    finally:
        logger.info("正在关闭好价羊毛监控 Web 服务...")
        if auto_start_task and not auto_start_task.done():
            auto_start_task.cancel()
            await asyncio.gather(auto_start_task, return_exceptions=True)
        auto_start_task = None
        await _stop_monitor_task()
        await notifier.close()
        await wechat_bridge.stop()


app = FastAPI(title="好价 & 母婴羊毛线报监控中心", version="2.1.0", lifespan=lifespan)


def configure_runtime(host: str, port: int, auto_start: bool = True) -> None:
    global auto_start_monitor
    runtime.set_server_address(host, port)
    auto_start_monitor = auto_start


def _mount_static() -> None:
    static_dir = runtime.get_static_dir()
    images_dir = runtime.get_images_dir()
    static_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir), html=True), name="static")
    app.mount("/images", StaticFiles(directory=str(images_dir)), name="images")


_mount_static()


@app.middleware("http")
async def limit_public_access(request: Request, call_next):
    path = request.url.path
    if path == "/api/health" or path.startswith("/images/") or path.startswith("/static/") or path == "/":
        return await call_next(request)

    if admin_api_token:
        header_token = request.headers.get("X-Admin-Token", "").strip()
        bearer = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        query_token = request.query_params.get("token", "").strip()
        if admin_api_token not in {header_token, bearer, query_token}:
            return JSONResponse({"success": False, "message": "缺少有效的访问令牌 (ADMIN_API_TOKEN)"}, status_code=401)
        return await call_next(request)

    client_host = request.client.host if request.client else ""
    if allow_public_api or is_private_or_loopback_host(client_host):
        return await call_next(request)
    return JSONResponse(
        {"success": False, "message": "公网 API 访问已限制，如需放开请设置 SMZDM_ALLOW_PUBLIC_API=true。"},
        status_code=403,
    )


@app.get("/api/health")
async def health():
    return {"success": True, "status": "ok", "monitor_running": monitor.running}


@app.get("/", response_class=HTMLResponse)
async def read_root():
    html_path = runtime.get_static_dir() / "index.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"))
    return HTMLResponse(
        content="<html><body><h1>好价羊毛监控中心</h1><p>前端资源尚未构建，请运行 npm run build。</p></body></html>"
    )


# ==================== 内置多品类预设库 API ====================
@app.get("/api/presets")
async def get_presets():
    existing_names = [s["name"] for s in db.get_schemes()]
    return {
        "success": True,
        "data": {
            "categories": PRESET_CATEGORIES,
            "presets": DEAL_PRESETS,
            "existing_names": existing_names,
        },
    }


@app.post("/api/presets/import")
async def import_presets(req: PresetImportRequest):
    created_ids = db.import_presets(
        DEAL_PRESETS,
        preset_keys=req.preset_keys,
        category=req.category,
    )
    if created_ids:
        if monitor.running and monitor_task and not monitor_task.done():
            for sid in created_ids:
                await monitor.restart_scheme(sid)
        else:
            await _ensure_monitor_started()
    return {
        "success": True,
        "message": f"已成功导入 {len(created_ids)} 个预设方案" if created_ids else "所选方案均已存在，无需重复导入",
        "data": {"created_ids": created_ids},
    }


# ==================== 监控方案与关键词 API ====================
@app.get("/api/schemes")
async def get_schemes():
    return {"success": True, "data": db.get_schemes()}


@app.get("/api/schemes/{scheme_id}")
async def get_scheme(scheme_id: int):
    scheme = db.get_scheme(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="方案不存在")
    scheme["keywords"] = db.get_keywords(scheme_id)
    scheme["recent_products"] = db.get_recent_products(scheme_id, 60)
    scheme["notification_stats"] = db.get_notification_stats(scheme_id)
    return {"success": True, "data": scheme}


@app.post("/api/schemes")
async def create_scheme(scheme: SchemeCreate):
    try:
        name = scheme.name.strip()
        initial_keyword = scheme.keyword.strip()
        if not name:
            raise ValueError("方案名称不能为空")
        if not initial_keyword:
            raise ValueError("新建方案必须填写初始关键词")
        scheme_id = db.create_scheme(
            name=name,
            description=scheme.description,
            refresh_interval=scheme.refresh_interval,
            category=scheme.category or "custom",
            dingtalk_webhook=scheme.dingtalk_webhook.strip(),
            dingtalk_secret=scheme.dingtalk_secret.strip(),
            wechat_enabled=scheme.wechat_enabled,
            wechat_account_id=scheme.wechat_account_id.strip(),
            wechat_targets=scheme.wechat_targets.strip(),
            wxpusher_enabled=scheme.wxpusher_enabled,
            wxpusher_app_token=scheme.wxpusher_app_token.strip(),
            wxpusher_uid=scheme.wxpusher_uid.strip(),
            bark_enabled=scheme.bark_enabled,
            bark_url=scheme.bark_url.strip(),
            mp_enabled=scheme.mp_enabled,
            mini_enabled=scheme.mini_enabled,
        )
        db.add_keyword(scheme_id, initial_keyword)
        if monitor.running and monitor_task and not monitor_task.done():
            await monitor.restart_scheme(scheme_id)
        else:
            await _ensure_monitor_started()
        return {"success": True, "data": {"id": scheme_id}}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/schemes/{scheme_id}")
async def update_scheme(scheme_id: int, scheme: SchemeUpdate):
    update_data = {key: value for key, value in scheme.model_dump().items() if value is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="没有提供更新数据")
    existing_scheme = db.get_scheme(scheme_id)
    if not existing_scheme:
        raise HTTPException(status_code=404, detail="方案不存在")
    if not db.update_scheme(scheme_id, **update_data):
        raise HTTPException(status_code=404, detail="方案不存在")
    await _sync_scheme_monitor_state(scheme_id, update_data)
    return {"success": True, "message": "方案更新成功"}


@app.delete("/api/schemes/{scheme_id}")
async def delete_scheme(scheme_id: int):
    if not db.delete_scheme(scheme_id):
        raise HTTPException(status_code=404, detail="方案不存在")
    await _stop_scheme_task(scheme_id)
    if monitor.running and not monitor.tasks:
        await _stop_monitor_task()
    return {"success": True, "message": "方案删除成功"}


@app.post("/api/schemes/{scheme_id}/scan-now")
async def scan_scheme_now(scheme_id: int):
    if not db.get_scheme(scheme_id):
        raise HTTPException(status_code=404, detail="方案不存在")
    stats = await monitor.scan_scheme_once(scheme_id)
    return {
        "success": True,
        "message": f"已完成巡检（扫描 {stats['scanned_keywords']} 个关键词，新入库 {stats['new_products']} 条）",
        "data": stats,
    }


@app.get("/api/schemes/{scheme_id}/keywords")
async def get_keywords(scheme_id: int):
    return {"success": True, "data": db.get_keywords(scheme_id)}


@app.post("/api/schemes/{scheme_id}/keywords")
async def add_keyword(scheme_id: int, keyword: KeywordCreate):
    if not db.get_scheme(scheme_id):
        raise HTTPException(status_code=404, detail="方案不存在")
    try:
        keyword_value = keyword.keyword.strip()
        if not keyword_value:
            raise ValueError("关键词不能为空")
        keyword_id = db.add_keyword(
            scheme_id=scheme_id,
            keyword=keyword_value,
            category_id=keyword.category_id,
            brand_id=keyword.brand_id,
            mall_id=keyword.mall_id,
            order_type=keyword.order_type,
            price_min=keyword.price_min,
            price_max=keyword.price_max,
            source_scope=keyword.source_scope,
            must_contain=keyword.must_contain,
            exclude_words=keyword.exclude_words,
            allow_unknown_price=keyword.allow_unknown_price,
        )
        if monitor.running and scheme_id not in monitor.tasks:
            await monitor.restart_scheme(scheme_id)
        elif not monitor.running:
            await _ensure_monitor_started()
        return {"success": True, "data": {"id": keyword_id}}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/keywords/{keyword_id}")
async def update_keyword(keyword_id: int, keyword: KeywordUpdate):
    update_data = {key: value for key, value in keyword.model_dump().items() if value is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="没有提供更新数据")
    if not db.update_keyword(keyword_id, **update_data):
        raise HTTPException(status_code=404, detail="关键词不存在")
    return {"success": True, "message": "关键词更新成功"}


@app.delete("/api/keywords/{keyword_id}")
async def delete_keyword(keyword_id: int):
    if not db.delete_keyword(keyword_id):
        raise HTTPException(status_code=404, detail="关键词不存在")
    return {"success": True, "message": "关键词删除成功"}


@app.get("/api/schemes/{scheme_id}/products")
async def get_products(scheme_id: int, limit: int = 60):
    return {"success": True, "data": db.get_recent_products(scheme_id, limit)}


@app.get("/api/monitor/status")
async def get_monitor_status():
    return {"success": True, "data": monitor.get_status()}


@app.post("/api/schemes/{scheme_id}/restart")
async def restart_scheme_monitor(scheme_id: int):
    if not db.get_scheme(scheme_id):
        raise HTTPException(status_code=404, detail="方案不存在")
    if not monitor.running:
        await _ensure_monitor_started()
    else:
        await monitor.restart_scheme(scheme_id)
    return {"success": True, "message": "方案监控已重启"}


# ==================== 多渠道推送测试 API ====================
@app.post("/api/test-webhook")
async def test_webhook(request: TestWebhookRequest):
    try:
        result = await notifier.test_webhook(request.webhook_url.strip(), request.secret.strip())
        return {"success": result, "message": "钉钉测试发送成功" if result else "钉钉测试发送失败，请检查 Webhook 和加签密钥"}
    except Exception as exc:
        return {"success": False, "message": f"测试失败: {exc}"}


@app.post("/api/test-bark")
async def test_bark(request: TestBarkRequest):
    bark = BarkNotifier()
    try:
        ok, msg = await bark.send(
            bark_url_or_keys=request.bark_url.strip(),
            title="🍼 好价与羊毛监控测试成功",
            body="💰 ¥1.90 | 天猫U先试用\n点击通知可直接跳转商品领券页！",
            click_url="https://www.smzdm.com",
            group=request.group or "好价羊毛监控",
            level=request.level or "timeSensitive",
            sound=request.sound or "",
        )
        return {"success": ok, "message": msg}
    finally:
        await bark.close()


@app.post("/api/test-wxpusher")
async def test_wxpusher(request: TestWxPusherRequest):
    wxpusher = WxPusherNotifier()
    try:
        result = await wxpusher.test_push(request.app_token.strip(), request.uid.strip())
        return {"success": result, "message": "WxPusher 公众号测试成功" if result else "WxPusher 发送失败"}
    except Exception as exc:
        return {"success": False, "message": f"测试失败: {exc}"}
    finally:
        await wxpusher.close()


@app.post("/api/test-pushplus")
async def test_pushplus(request: TestPushPlusRequest):
    pp = PushPlusNotifier()
    try:
        ok, msg = await pp.send_markdown(
            token=request.token.strip(),
            title="🍼 好价羊毛监控 PushPlus 测试",
            content="### PushPlus 微信公众号配置成功\n- **示例商品**: 婴儿纸尿裤试用装 4片\n- **到手价**: ¥0.01 包邮",
        )
        return {"success": ok, "message": msg}
    finally:
        await pp.close()


@app.post("/api/test-wechat-mp")
async def test_wechat_mp(request: TestWeChatMPRequest):
    wx_cloud = WeChatCloudAPINotifier()
    try:
        demo_ctx = {
            "id": "test_1001",
            "title": "好奇皇家御裤纸尿裤试用装4片",
            "price": "¥1.90",
            "price_num": 1.9,
            "mall": "天猫精选",
            "source": "smzdm",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "scheme": "母婴试用羊毛",
            "keyword": "纸尿裤 试用",
        }
        ok, msg = await wx_cloud.send_mp_template(
            appid=request.appid.strip(),
            secret=request.secret.strip(),
            template_id=request.template_id.strip(),
            openids=request.openids.strip(),
            context=demo_ctx,
            click_url="https://www.smzdm.com",
            data_template_json=request.data_template.strip(),
            mini_appid=request.mini_appid.strip(),
            mini_page=request.mini_page.strip(),
        )
        return {"success": ok, "message": msg}
    finally:
        await wx_cloud.close()


@app.post("/api/test-wx-mini")
async def test_wx_mini(request: TestWxMiniRequest):
    wx_cloud = WeChatCloudAPINotifier()
    try:
        demo_ctx = {
            "id": "test_1001",
            "title": "好奇纸尿裤试用装4片",
            "price": "¥1.90",
            "price_num": 1.9,
            "mall": "天猫精选",
            "source": "smzdm",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "scheme": "母婴试用羊毛",
            "keyword": "纸尿裤 试用",
        }
        ok, msg = await wx_cloud.send_mini_subscribe(
            appid=request.appid.strip(),
            secret=request.secret.strip(),
            template_id=request.template_id.strip(),
            openids=request.openids.strip(),
            context=demo_ctx,
            page=request.page.strip() or "pages/index/index",
            click_url="https://www.smzdm.com",
            data_template_json=request.data_template.strip(),
        )
        return {"success": ok, "message": msg}
    finally:
        await wx_cloud.close()


@app.post("/api/test-custom-webhook")
async def test_custom_webhook(request: TestCustomWebhookRequest):
    wh = CustomWebhookNotifier()
    try:
        ok, msg = await wh.send_event(
            webhook_url=request.webhook_url.strip(),
            secret=request.secret.strip(),
            payload={
                "event": "test",
                "sent_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "scheme": {"id": 0, "name": "测试方案", "category": "baby_trial"},
                "deal": {
                    "id": "test_1001",
                    "title": "好奇纸尿裤试用装 4片装",
                    "price": "¥1.90",
                    "price_num": 1.9,
                    "mall": "天猫U先",
                    "source": "smzdm",
                    "url": "https://www.smzdm.com",
                    "image_url": "",
                },
            },
        )
        return {"success": ok, "message": msg}
    finally:
        await wh.close()


# ==================== 兼容原版微信桥接 API ====================
@app.get("/api/wechat/status")
async def get_wechat_status():
    return {"success": True, "data": await wechat_bridge.status()}


@app.get("/api/wechat/account")
async def get_wechat_account():
    try:
        account = await wechat_bridge._fetch_account()
        return {"success": True, "data": account}
    except Exception as exc:
        return {"success": False, "message": str(exc), "data": None}


@app.post("/api/wechat/reload")
async def reload_wechat_accounts():
    result = await wechat_bridge.request("POST", "/api/wechat/reload")
    wechat_bridge._invalidate_cache()
    return result


@app.get("/api/wechat/conversations")
async def get_wechat_conversations(account_id: str = ""):
    if not await wechat_bridge.is_healthy():
        return {"success": True, "data": []}
    suffix = f"?account_id={account_id.strip()}" if account_id.strip() else ""
    return await wechat_bridge.request("GET", f"/api/wechat/conversations{suffix}")


@app.put("/api/wechat/conversations/{conversation_id}/remark")
async def set_conversation_remark(conversation_id: str, body: ConversationRemarkUpdate):
    return await wechat_bridge.request(
        "PUT",
        f"/api/wechat/conversations/{conversation_id}/remark",
        {"remark": body.remark.strip()},
    )


@app.post("/api/wechat/login/start")
async def start_wechat_login():
    return await wechat_bridge.request("POST", "/api/wechat/login/start")


@app.get("/api/wechat/login/status/{login_id}")
async def get_wechat_login_status(login_id: str):
    return await wechat_bridge.request("GET", f"/api/wechat/login/status/{login_id}")


@app.post("/api/wechat/login/cancel/{login_id}")
async def cancel_wechat_login(login_id: str):
    return await wechat_bridge.request("POST", f"/api/wechat/login/cancel/{login_id}")


@app.post("/api/test-wechat")
async def test_wechat(request: TestWeChatRequest):
    try:
        data = await wechat_bridge.request("POST", "/api/wechat/send", {
            "account_id": request.account_id.strip(),
            "conversation_id": request.conversation_id.strip(),
            "targets": request.targets.strip(),
            "text": request.text.strip() or "好价监控微信测试消息",
            "media_url": request.media_url.strip(),
            "media_path": request.media_path.strip(),
        })
        return {"success": bool(data.get("success")), "message": "微信测试发送成功", "data": data}
    except Exception as exc:
        return {"success": False, "message": f"微信测试发送失败: {exc}"}


# ==================== 系统状态与全局配置 API ====================
@app.get("/api/system/info")
async def get_system_info():
    schemes = db.get_schemes()
    total_keywords = sum(len(db.get_keywords(scheme["id"])) for scheme in schemes)
    return {
        "success": True,
        "data": {
            "total_schemes": len(schemes),
            "active_schemes": len([scheme for scheme in schemes if scheme["is_active"]]),
            "total_keywords": total_keywords,
            "monitor_running": monitor.running,
            "running_tasks": len(monitor.tasks),
            "database_path": str(runtime.get_database_path()),
            "data_dir": str(runtime.get_data_dir()),
            "log_file": str(runtime.get_log_file()),
            "server_url": runtime.get_server_base_url(),
        },
    }


@app.get("/api/global-settings")
async def get_global_settings():
    return {"success": True, "data": db.get_global_settings()}


@app.put("/api/global-settings")
async def update_global_settings(settings: Dict[str, Any] = Body(...)):
    db.update_global_settings(settings)
    return {"success": True, "message": "全局设置已更新", "data": db.get_global_settings()}


_uvicorn_server = None


@app.post("/api/desktop/shutdown")
async def desktop_shutdown():
    if _uvicorn_server is not None:
        _uvicorn_server.should_exit = True
    else:
        import signal
        os.kill(os.getpid(), signal.SIGTERM)
    return {"success": True}


@app.post("/api/server/restart")
async def restart_server(request: ServerPortUpdate):
    new_port = request.port
    db.update_global_settings({"server_port": str(new_port)})
    runtime.set_server_address(runtime.get_server_host(), new_port)
    if _uvicorn_server is not None:
        _uvicorn_server.should_exit = True
    else:
        import signal
        os.kill(os.getpid(), signal.SIGTERM)
    return {"success": True, "message": "服务端口已更新，正在重启...", "new_port": new_port}


if __name__ == "__main__":
    import uvicorn

    runtime.configure_logging()
    runtime.set_server_address(runtime.DEFAULT_HOST, runtime.DEFAULT_PORT)
    uvicorn.run(app, host=runtime.DEFAULT_HOST, port=runtime.DEFAULT_PORT, log_level="info")
