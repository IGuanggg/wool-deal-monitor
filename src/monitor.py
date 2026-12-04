#!/usr/bin/env python3
"""
多品类好价 & 母婴羊毛线报监控核心引擎
支持：
- 双源并发抓取：什么值得买好价流 + 线报酷开放 API + 自定义 RSS/Atom
- 精准规则过滤：价格区间、标题智能提价、必含词组、排除黑名单
- 全渠道即时推送：Bark、钉钉加签卡片、微信公众号（WxPusher / PushPlus / 官方模板消息）、微信小程序（官方订阅消息 / 云函数 Webhook）
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import datetime
from html import unescape
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import aiohttp

from . import runtime
from .database import DatabaseManager
from .dingtalk_notifier import DingTalkNotifier
from .image_cache import ImageCache
from .network_utils import is_public_host as host_is_public, is_public_url as url_is_public
from .notifiers_ext import (
    BarkNotifier,
    CustomWebhookNotifier,
    FeishuAppNotifier,
    FeishuNotifier,
    PushPlusNotifier,
    WeChatCloudAPINotifier,
)
from .hxm5_crawler import Hxm5Crawler
from .rebate_converter import RebateConverter
from .wechat_notifier import WeChatNotifier
from .wxpusher_notifier import WxPusherNotifier
from .xianbao_crawler import XianbaoAggregator, matches_text_rules, parse_deal_price

logger = logging.getLogger(__name__)


def _as_bool(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


class SMZDMMonitor:
    def __init__(self, db_path: str = None, notifier: DingTalkNotifier = None):
        db_path = db_path or str(runtime.get_database_path())
        self.db = DatabaseManager(db_path)
        self.notifier = notifier or DingTalkNotifier()
        self.bark_notifier = BarkNotifier()
        self.pushplus_notifier = PushPlusNotifier()
        self.wx_cloud_notifier = WeChatCloudAPINotifier()
        self.feishu_notifier = FeishuNotifier()
        self.feishu_app_notifier = FeishuAppNotifier()
        self.custom_webhook_notifier = CustomWebhookNotifier()
        self.wechat_notifier = WeChatNotifier(
            bridge_url=os.getenv("WECHAT_BRIDGE_URL", "http://127.0.0.1:18012"),
            token=os.getenv("WECHAT_BRIDGE_TOKEN", ""),
        )
        self.wxpusher_notifier = WxPusherNotifier()
        self.xianbao_aggregator = XianbaoAggregator()
        self.rebate_converter = RebateConverter()
        self.image_cache = ImageCache(db_path=db_path)
        self.api_base_url = os.getenv("SMZDM_API_BASE_URL", "https://api.smzdm.com/v1/list")
        self.running = False
        self.tasks: Dict[int, asyncio.Task] = {}
        self._wechat_alert_sent = False
        try:
            self.max_concurrency = max(1, int(os.getenv("SMZDM_MONITOR_CONCURRENCY", "3")))
        except ValueError:
            self.max_concurrency = 3
        self.keyword_semaphore: Optional[asyncio.Semaphore] = None

    async def fetch_smzdm_products(
        self,
        session: aiohttp.ClientSession,
        keyword: str,
        **params,
    ) -> List[Dict[str, Any]]:
        """拉取什么值得买好价频道商品（保留国内好价1 / 发现2 / 海淘5，剔除好文评测11）。"""
        try:
            api_params = {
                "keyword": keyword,
                "category_id": params.get("category_id", ""),
                "brand_id": params.get("brand_id", ""),
                "mall_id": params.get("mall_id", ""),
                "order": params.get("order_type", "time"),
                "limit": params.get("limit", 20),
                "offset": params.get("offset", 0),
                "f": "wxapp",
                "wxapp": "zdmapp",
            }

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://search.smzdm.com/",
            }

            async with session.get(self.api_base_url, params=api_params, headers=headers) as response:
                if response.status == 200:
                    data = await response.json(content_type=None)
                    if str(data.get("error_code", "1")) == "0":
                        rows = data.get("data", {}).get("rows", [])
                        deal_channels = {"1", "2", "5"}
                        deal_rows: List[Dict[str, Any]] = []
                        for row in rows:
                            ch = str(row.get("article_channel_id", "")).strip()
                            if ch in deal_channels:
                                row["source"] = "smzdm"
                                deal_rows.append(row)
                        return deal_rows
                    logger.warning("SMZDM API 返回错误: %s", data.get("error_msg", "未知错误"))
                else:
                    logger.warning("SMZDM HTTP 状态码异常: %s", response.status)
        except Exception as exc:
            logger.error("请求什么值得买接口异常 (%s): %s", keyword, exc)

        return []

    async def fetch_products_multi_source(
        self,
        session: aiohttp.ClientSession,
        keyword_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """按关键词的数据源范围（all / smzdm / xianbao）聚合多源线报。"""
        keyword = keyword_data["keyword"]
        scope = (keyword_data.get("source_scope") or "all").strip().lower()
        price_min = float(keyword_data.get("price_min") or 0)
        price_max = float(keyword_data.get("price_max") or 999999)

        fetch_jobs = []
        if scope in ("all", "smzdm"):
            fetch_jobs.append(
                self.fetch_smzdm_products(
                    session,
                    keyword,
                    category_id=keyword_data.get("category_id", ""),
                    brand_id=keyword_data.get("brand_id", ""),
                    mall_id=keyword_data.get("mall_id", ""),
                    order_type=keyword_data.get("order_type", "time"),
                    limit=20,
                )
            )

        if scope in ("all", "hxm5"):
            hxm5_enabled = _as_bool(self.db.get_config("hxm5_enabled"), True)
            if hxm5_enabled:
                hxm5_base = (self.db.get_config("hxm5_base_url") or "").strip()
                hxm5_pages = self.db.get_config("hxm5_search_pages") or "1"
                try:
                    pages = int(str(hxm5_pages).strip() or 1)
                except ValueError:
                    pages = 1
                crawler = Hxm5Crawler(
                    base_url=hxm5_base,
                    relay_key=os.getenv("HXM5_RELAY_KEY", "").strip(),
                )
                fetch_jobs.append(
                    crawler.fetch_search(
                        session=session,
                        keyword=keyword,
                        pages=pages,
                        limit=20,
                    )
                )

        if scope in ("all", "xianbao"):
            xianbao_enabled = _as_bool(self.db.get_config("xianbao_enabled"), True)
            if xianbao_enabled:
                base_url = self.db.get_config("xianbao_base_url") or "https://new.xianbao.fun"
                fetch_jobs.append(
                    self.xianbao_aggregator.fetch_xianbao_search(
                        session=session,
                        keyword=keyword,
                        base_url=base_url,
                        price_min=price_min,
                        price_max=price_max,
                        limit=20,
                    )
                )
            raw_rss = self.db.get_config("custom_rss_urls") or ""
            rss_urls = [u.strip() for u in raw_rss.splitlines() if u.strip()]
            if rss_urls:
                fetch_jobs.append(
                    self.xianbao_aggregator.fetch_custom_rss(
                        session=session,
                        rss_urls=rss_urls,
                        keyword=keyword,
                    )
                )

        if not fetch_jobs:
            return []

        results = await asyncio.gather(*fetch_jobs, return_exceptions=True)
        combined: List[Dict[str, Any]] = []
        for res in results:
            if isinstance(res, Exception):
                logger.warning("多源抓取子任务异常: %s", res)
                continue
            if isinstance(res, list):
                combined.extend(res)
        return combined

    def filter_products(
        self,
        products: List[Dict[str, Any]],
        keyword_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """执行必含词、排除词黑名单与价格区间精准过滤。"""
        price_min = float(keyword_data.get("price_min") or 0)
        price_max = float(keyword_data.get("price_max") or 999999)
        must_contain = str(keyword_data.get("must_contain") or "")
        exclude_words = str(keyword_data.get("exclude_words") or "")
        allow_unknown_price = _as_bool(keyword_data.get("allow_unknown_price"), True)

        has_price_limit = price_min > 0 or price_max < 999999
        filtered: List[Dict[str, Any]] = []

        for product in products:
            title = self._clean_display_text(product.get("article_title"), "")
            if not title:
                continue

            if not matches_text_rules(title, must_contain=must_contain, exclude_words=exclude_words):
                summary = self._clean_display_text(product.get("article_summary"), "")
                if not summary or not matches_text_rules(
                    f"{title} {summary}",
                    must_contain=must_contain,
                    exclude_words=exclude_words,
                ):
                    continue

            parsed_price = product.get("parsed_price")
            if parsed_price is None:
                parsed_price = parse_deal_price(product.get("article_price"), title)
                product["parsed_price"] = parsed_price

            if has_price_limit:
                if parsed_price is None:
                    if not allow_unknown_price:
                        continue
                elif not (price_min <= parsed_price <= price_max):
                    continue

            filtered.append(product)

        return filtered

    def _clean_display_text(self, value: Any, default: str = "") -> str:
        if value is None:
            return default
        text = unescape(re.sub(r"<[^>]+>", "", str(value))).strip()
        text = re.sub(r"\s+", " ", text)
        return text or default

    def format_price_text(self, product: Dict[str, Any]) -> str:
        for field in ("article_price", "article_subtitle", "real_price_title", "price"):
            price = self._clean_display_text(product.get(field))
            if price:
                return price
        if product.get("parsed_price") is not None:
            val = product["parsed_price"]
            return "免费领" if val == 0 else f"¥{val:g}"
        return "见详情"

    def format_product_time(self, product: Dict[str, Any]) -> str:
        timestamp_text = ""
        timestamp = product.get("publish_date_lt") or product.get("article_publish_time")
        if timestamp:
            try:
                ts = int(float(timestamp))
                if ts > 10_000_000_000:
                    ts = ts // 1000
                timestamp_text = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
            except (TypeError, ValueError, OSError):
                pass

        for field in ("article_format_date", "article_date", "pubdate", "date"):
            product_time = self._clean_display_text(product.get(field))
            if product_time:
                if timestamp_text and re.fullmatch(r"\d{1,2}:\d{2}", product_time):
                    return timestamp_text
                return product_time

        return timestamp_text or datetime.now().strftime("%Y-%m-%d %H:%M")

    def get_product_image_url(self, product: Dict[str, Any]) -> str:
        for field in ("article_pic", "focus_pic_url", "article_image", "image_url", "pic_url"):
            image_url = self._clean_display_text(product.get(field))
            if image_url:
                return image_url
        return ""

    def normalize_image_url(self, image_url: str) -> str:
        image_url = self._clean_display_text(image_url)
        if not image_url:
            return ""
        if image_url.startswith("//"):
            return f"https:{image_url}"

        parsed = urlparse(image_url)
        hostname = parsed.hostname or ""
        if parsed.scheme == "http" and hostname.endswith(("zdmimg.com", "smzdm.com")):
            return "https://" + image_url[len("http://"):]
        if parsed.scheme in ("http", "https"):
            return image_url
        return ""

    def is_public_host(self, host: str) -> bool:
        return host_is_public(host)

    def is_public_url(self, url: str) -> bool:
        return url_is_public(url)

    async def get_dingtalk_image_url(self, image_url: str) -> str:
        source_image_url = self.normalize_image_url(image_url)
        if not source_image_url:
            return ""

        image_config = self.db.get_image_server_config()
        if self.is_public_host(str(image_config.get("host", ""))):
            try:
                local_url = await self.image_cache.cache_and_get_local_url(
                    source_image_url,
                    server_host=image_config["host"],
                    server_port=image_config["port"],
                )
                if local_url:
                    return local_url
            except Exception as exc:
                logger.warning("缓存商品图片失败: %s", exc)

            if self.is_public_url(source_image_url):
                return source_image_url
            return ""

        if self.is_public_url(source_image_url):
            return source_image_url
        return ""

    async def get_wechat_image_path(self, image_url: str) -> str:
        source_image_url = self.normalize_image_url(image_url)
        if not source_image_url:
            return ""
        try:
            cache_path = await self.image_cache.cache_and_get_path(source_image_url)
            return str(cache_path) if cache_path else ""
        except Exception as exc:
            logger.warning("缓存微信本地图片失败: %s", exc)
            return ""

    async def monitor_keyword(
        self,
        session: aiohttp.ClientSession,
        scheme_id: int,
        keyword_data: Dict[str, Any],
        notify_on_initial: bool = False,
    ) -> List[Dict[str, Any]]:
        """执行单个关键词的多源抓取、规则过滤与去重入库。"""
        try:
            kw_id = keyword_data["id"]
            is_initial_run = (
                not _as_bool(keyword_data.get("initialized"), False)
                and not self.db.has_keyword_history(kw_id)
            )

            if self.keyword_semaphore is None:
                self.keyword_semaphore = asyncio.Semaphore(self.max_concurrency)

            async with self.keyword_semaphore:
                raw_products = await self.fetch_products_multi_source(session, keyword_data)

            filtered_products = self.filter_products(raw_products, keyword_data)

            new_products: List[Dict[str, Any]] = []
            for product in filtered_products:
                product["matched_keyword"] = keyword_data["keyword"]
                product_id = self.db.add_product(scheme_id, kw_id, product)
                if product_id:
                    product["db_id"] = product_id
                    new_products.append(product)
                    logger.info(
                        "发现新线报 [%s]: %s (%s)",
                        product.get("source", "smzdm"),
                        product.get("article_title", "")[:45],
                        product.get("article_price", ""),
                    )

            if not _as_bool(keyword_data.get("initialized"), False):
                self.db.update_keyword(kw_id, initialized=1)

            if is_initial_run and not notify_on_initial:
                logger.info(
                    "关键词 '%s' 首次初始化入库 %s 条基准商品，跳过历史刷屏推送；后续新增将实时推送。",
                    keyword_data["keyword"],
                    len(new_products),
                )
                return []

            return new_products
        except Exception as exc:
            logger.error("监控关键词 '%s' 异常: %s", keyword_data.get("keyword"), exc)
            return []

    def _get_rebate_settings(self) -> Dict[str, str]:
        raw = self.db.get_global_settings()
        return {k: str(v.get("value") or "") for k, v in raw.items()}

    @staticmethod
    def _build_rebate_summary(product: Dict[str, Any]) -> str:
        if not product.get("rebate_converted"):
            return ""
        parts: List[str] = []
        amt = str(product.get("rebate_amount") or "").strip()
        rate = str(product.get("rebate_rate") or "").strip()
        if amt:
            parts.append(f"预估返¥{amt}")
        if rate:
            rate_str = rate if rate.endswith("%") else f"{rate}%"
            parts.append(f"比例{rate_str}")
        if not parts:
            parts.append(product.get("rebate_provider") or "已走返利")
        return " · ".join(parts)

    async def _apply_rebate_to_products(self, products: List[Dict[str, Any]]) -> None:
        """
        对新品执行链接剥壳与返利转链：
        - 什么值得买 (smzdm)：默认遵守 rebate_skip_smzdm=true 不转链，保留原攻略链接
        - 线报源 (hxm5 / xianbao / rss)：自动剥壳提取真实电商直达链接，开启 rebate_enabled 时自动转为个人返利链接
        """
        if not products:
            return
        cfg = self._get_rebate_settings()
        for product in products:
            try:
                before_url = str(product.get("article_url") or "")
                await self.rebate_converter.enrich_product_with_rebate(product, cfg)
                summary = self._build_rebate_summary(product)
                product["rebate_info"] = summary
                after_url = str(product.get("article_url") or "")
                db_id = product.get("db_id")
                if db_id and (
                    product.get("rebate_converted")
                    or product.get("direct_unwrapped")
                    or (after_url and after_url != before_url)
                ):
                    self.db.update_product_rebate(
                        product_id=int(db_id),
                        final_url=after_url or before_url,
                        rebate_converted=bool(product.get("rebate_converted")),
                        rebate_info=summary,
                        updated_raw_data=product,
                    )
            except Exception as exc:
                logger.warning("单条商品自动剥壳/返利转链异常: %s", exc)

    async def scan_scheme_once(self, scheme_id: int, force_notify_initial: bool = False) -> Dict[str, Any]:
        """手动立即触发一次指定方案扫描（供 Web 后台「立即巡检」调用）。"""
        scheme = self.db.get_scheme(scheme_id)
        if not scheme:
            return {"scanned_keywords": 0, "new_products": 0}
        keywords = self.db.get_keywords(scheme_id)
        if not keywords:
            return {"scanned_keywords": 0, "new_products": 0}

        timeout = aiohttp.ClientTimeout(total=25, connect=8, sock_read=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            tasks = [
                self.monitor_keyword(
                    session,
                    scheme_id,
                    kw,
                    notify_on_initial=force_notify_initial,
                )
                for kw in keywords
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

        all_new: List[Dict[str, Any]] = []
        for res in results:
            if isinstance(res, list) and res:
                all_new.extend(res)

        if all_new:
            await self._apply_rebate_to_products(all_new)
            await self.send_notifications(scheme, all_new, allow_when_stopped=True)
        self.db.update_scheme(scheme_id, updated_at=datetime.now().isoformat())
        return {"scanned_keywords": len(keywords), "new_products": len(all_new)}

    async def monitor_scheme(self, scheme_id: int):
        """常驻轮询监控单个方案。"""
        scheme = self.db.get_scheme(scheme_id)
        if not scheme or not scheme["is_active"]:
            return

        logger.info("启动方案监控: %s", scheme["name"])

        timeout = aiohttp.ClientTimeout(total=25, connect=8, sock_read=15)
        connector = aiohttp.TCPConnector(limit=self.max_concurrency, limit_per_host=self.max_concurrency)
        async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
            while self.running and scheme_id in self.tasks:
                try:
                    scheme = self.db.get_scheme(scheme_id)
                    if not scheme or not scheme["is_active"]:
                        break

                    keywords = self.db.get_keywords(scheme_id)
                    if not keywords:
                        logger.warning("方案 %s 暂无启用关键词", scheme["name"])
                        await asyncio.sleep(max(15, int(scheme.get("refresh_interval") or 60)))
                        continue

                    tasks = [self.monitor_keyword(session, scheme_id, kw) for kw in keywords]
                    results = await asyncio.gather(*tasks, return_exceptions=True)

                    if not self.running or scheme_id not in self.tasks:
                        break

                    all_new_products: List[Dict[str, Any]] = []
                    for result in results:
                        if isinstance(result, Exception):
                            logger.error("关键词子任务异常: %s", result)
                            continue
                        if result:
                            all_new_products.extend(result)

                    if all_new_products:
                        await self._apply_rebate_to_products(all_new_products)
                        await self.send_notifications(scheme, all_new_products)

                    self.db.update_scheme(scheme_id, updated_at=datetime.now().isoformat())
                    logger.info(
                        "方案 [%s] 本轮扫描完成，新增匹配=%s",
                        scheme["name"],
                        len(all_new_products),
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.error("监控方案 %s 执行异常: %s", scheme_id, exc)

                interval = max(20, int(scheme.get("refresh_interval") or 60))
                for _ in range(interval):
                    if not self.running or scheme_id not in self.tasks:
                        break
                    await asyncio.sleep(1)

    async def send_notifications(
        self,
        scheme: Dict[str, Any],
        products: List[Dict[str, Any]],
        allow_when_stopped: bool = False,
    ) -> None:
        """统一分发所有已配置的通知渠道（Bark / 钉钉 / 公众号 / 小程序 / 微信桥接）。"""
        if not products:
            return

        # 读取全局渠道配置
        global_dingtalk_webhook = self.db.get_config("dingtalk_webhook") or ""
        global_dingtalk_secret = self.db.get_config("dingtalk_secret") or ""

        global_bark_enabled = _as_bool(self.db.get_config("bark_enabled"), True)
        global_bark_url = self.db.get_config("bark_url") or ""
        bark_group = self.db.get_config("bark_group") or scheme.get("name") or "好价羊毛监控"
        bark_level = self.db.get_config("bark_level") or "timeSensitive"
        bark_sound = self.db.get_config("bark_sound") or ""

        global_wxpusher_token = self.db.get_config("wxpusher_app_token") or ""
        global_wxpusher_uid = self.db.get_config("wxpusher_uid") or ""

        pushplus_enabled = _as_bool(self.db.get_config("pushplus_enabled"), False)
        pushplus_token = self.db.get_config("pushplus_token") or ""

        wechat_mp_enabled = _as_bool(self.db.get_config("wechat_mp_enabled"), False)
        wechat_mp_appid = self.db.get_config("wechat_mp_appid") or ""
        wechat_mp_secret = self.db.get_config("wechat_mp_secret") or ""
        wechat_mp_tpl_id = self.db.get_config("wechat_mp_template_id") or ""
        wechat_mp_openids = self.db.get_config("wechat_mp_openids") or ""
        wechat_mp_data_tpl = self.db.get_config("wechat_mp_data_template") or ""
        wechat_mp_mini_appid = self.db.get_config("wechat_mp_mini_appid") or ""
        wechat_mp_mini_page = self.db.get_config("wechat_mp_mini_page") or ""

        feishu_enabled = _as_bool(self.db.get_config("feishu_enabled"), False)
        feishu_webhook = self.db.get_config("feishu_webhook") or ""
        feishu_secret = self.db.get_config("feishu_secret") or ""
        feishu_app_id = self.db.get_config("feishu_app_id") or ""
        feishu_app_secret = self.db.get_config("feishu_app_secret") or ""
        feishu_chat_id = self.db.get_config("feishu_chat_id") or ""

        wx_mini_enabled = _as_bool(self.db.get_config("wx_mini_enabled"), False)
        wx_mini_appid = self.db.get_config("wx_mini_appid") or ""
        wx_mini_secret = self.db.get_config("wx_mini_secret") or ""
        wx_mini_tpl_id = self.db.get_config("wx_mini_template_id") or ""
        wx_mini_openids = self.db.get_config("wx_mini_openids") or ""
        wx_mini_page = self.db.get_config("wx_mini_page") or "pages/index/index"
        wx_mini_data_tpl = self.db.get_config("wx_mini_data_template") or ""

        custom_wh_enabled = _as_bool(self.db.get_config("custom_webhook_enabled"), False)
        custom_wh_url = self.db.get_config("custom_webhook_url") or ""
        custom_wh_secret = self.db.get_config("custom_webhook_secret") or ""

        # 判断各通道在当前方案是否激活
        dingtalk_webhook = scheme.get("dingtalk_webhook") or global_dingtalk_webhook
        dingtalk_secret = scheme.get("dingtalk_secret") or global_dingtalk_secret

        scheme_bark_on = _as_bool(scheme.get("bark_enabled"), True)
        bark_target = (scheme.get("bark_url") or "").strip() or (global_bark_url if global_bark_enabled else "")
        use_bark = bool(scheme_bark_on and bark_target)

        scheme_wxpusher_on = _as_bool(scheme.get("wxpusher_enabled"), True)
        wxpusher_token = scheme.get("wxpusher_app_token") or global_wxpusher_token
        wxpusher_uid = scheme.get("wxpusher_uid") or global_wxpusher_uid
        use_wxpusher = bool(scheme_wxpusher_on and wxpusher_token and wxpusher_uid)

        scheme_mp_on = _as_bool(scheme.get("mp_enabled"), True)
        use_pushplus = bool(scheme_mp_on and pushplus_enabled and pushplus_token)
        use_wechat_mp = bool(
            scheme_mp_on
            and wechat_mp_enabled
            and wechat_mp_appid
            and wechat_mp_secret
            and wechat_mp_tpl_id
            and wechat_mp_openids
        )

        scheme_feishu_on = _as_bool(scheme.get("feishu_enabled"), True)
        scheme_feishu_webhook = (scheme.get("feishu_webhook") or "").strip()
        scheme_feishu_chat_id = (scheme.get("feishu_chat_id") or "").strip()
        eff_feishu_webhook = scheme_feishu_webhook or feishu_webhook.strip()
        eff_feishu_chat_id = scheme_feishu_chat_id or feishu_chat_id.strip()
        has_scheme_feishu_override = bool(scheme_feishu_webhook or scheme_feishu_chat_id)
        has_feishu_app_triplet = bool(feishu_app_id.strip() and feishu_app_secret.strip() and eff_feishu_chat_id)
        if scheme_feishu_chat_id:
            use_feishu_app = has_feishu_app_triplet
        elif scheme_feishu_webhook:
            use_feishu_app = False
        else:
            use_feishu_app = has_feishu_app_triplet
        use_feishu = bool(
            scheme_feishu_on
            and (feishu_enabled or has_scheme_feishu_override)
            and (eff_feishu_webhook or has_feishu_app_triplet)
        )

        scheme_mini_on = _as_bool(scheme.get("mini_enabled"), True)
        use_wx_mini = bool(
            scheme_mini_on
            and wx_mini_enabled
            and wx_mini_appid
            and wx_mini_secret
            and wx_mini_tpl_id
            and wx_mini_openids
        )
        use_custom_wh = bool(scheme_mini_on and custom_wh_enabled and custom_wh_url)
        use_local_wechat = _as_bool(scheme.get("wechat_enabled"), False)

        if not any([
            dingtalk_webhook,
            use_bark,
            use_wxpusher,
            use_pushplus,
            use_wechat_mp,
            use_feishu,
            use_wx_mini,
            use_custom_wh,
            use_local_wechat,
        ]):
            logger.debug("方案 [%s] 未启用任何可用通知渠道，仅入库展示", scheme.get("name"))
            return

        for product in products:
            if not self.running and not allow_when_stopped:
                break

            try:
                product_title = self._clean_display_text(product.get("article_title"), "未命名好价")[:90]
                price_text = self.format_price_text(product)
                mall = self._clean_display_text(product.get("article_mall"), "精选渠道")
                product_time = self.format_product_time(product)
                sent_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                article_url = product.get("article_url", "")
                source_article_url = product.get("source_article_url", "")
                rebate_converted = bool(product.get("rebate_converted"))
                direct_unwrapped = bool(product.get("direct_unwrapped"))
                direct_links = product.get("direct_links") or []
                rebate_info = str(product.get("rebate_info") or "")
                rebate_tpwd = str(product.get("rebate_tpwd") or "")
                pic_url = self.normalize_image_url(self.get_product_image_url(product))
                source_tag = product.get("source", "smzdm")
                matched_kw = product.get("matched_keyword", "")
                db_id = product.get("db_id") or 0

                plat_names = {"jd": "京东", "taobao": "淘宝/天猫", "pdd": "拼多多", "vip": "唯品会"}
                primary_btn_label = (
                    "💸 走我的返利直达"
                    if rebate_converted
                    else ("🚀 直达商品/领券页" if direct_unwrapped else "查看详情/领券")
                )

                card_title = f"【{price_text}】{product_title[:36]}"
                message_parts = [
                    f"### {product_title}",
                    "",
                    f"- **到手价**: {price_text}",
                    f"- **自购返利**: 💸 {rebate_info}" if rebate_converted and rebate_info else "",
                    "- **直达模式**: 🚀 已自动剥壳直达商品页" if (direct_unwrapped and not rebate_converted) else "",
                    f"- **专属淘口令**: `{rebate_tpwd}`" if rebate_tpwd else "",
                    f"- **来源渠道**: {mall}",
                    f"- **命中词**: {matched_kw}" if matched_kw else "",
                    f"- **发布时间**: {product_time}" if product_time else "",
                ]
                message_parts = [line for line in message_parts if line != ""]

                public_image_url = ""
                if pic_url and dingtalk_webhook:
                    public_image_url = await self.get_dingtalk_image_url(pic_url)
                    if public_image_url:
                        message_parts.append("")
                        message_parts.append(f"![商品图片]({public_image_url})")

                if len(direct_links) > 1:
                    message_parts.append("")
                    message_parts.append("**线报内直达链接**:")
                    for idx, dl in enumerate(direct_links, start=1):
                        p_name = plat_names.get(dl.get("platform", ""), "商品")
                        tag = "💸 返利直达" if dl.get("converted") else "🚀 直达链接"
                        dl_url = dl.get("url") or ""
                        dl_tpwd = dl.get("tpwd") or ""
                        if dl_url:
                            extra = f" | 口令 `{dl_tpwd}`" if dl_tpwd else ""
                            message_parts.append(f"{idx}. [{tag} · {p_name}]({dl_url}){extra}")
                        elif dl_tpwd:
                            message_parts.append(f"{idx}. {tag} · {p_name} 口令: `{dl_tpwd}`")

                if article_url:
                    message_parts.append("")
                    message_parts.append(f"[{primary_btn_label}]({article_url})")
                if source_article_url and source_article_url != article_url:
                    message_parts.append(f"[查看原线报/凑单说明]({source_article_url})")

                markdown_body = "\n".join(message_parts)
                context = {
                    "id": str(product.get("article_id", "")),
                    "title": product_title,
                    "price": price_text,
                    "price_num": product.get("parsed_price"),
                    "mall": mall,
                    "source": source_tag,
                    "time": product_time or sent_time,
                    "scheme": scheme.get("name", ""),
                    "keyword": matched_kw,
                    "rebate_converted": rebate_converted,
                    "direct_unwrapped": direct_unwrapped,
                    "rebate_info": rebate_info,
                    "tpwd": rebate_tpwd,
                }

                sent_any = False

                # 1. Bark (iPhone)
                if use_bark:
                    bark_lines = [f"💰 {price_text} | {mall}"]
                    if rebate_converted:
                        bark_lines.append(f"💸 已转我的返利 ({rebate_info or '点击直达'})")
                    elif direct_unwrapped:
                        bark_lines.append("🚀 已剥壳提取直达链接（点击免二次跳转）")
                    if rebate_tpwd:
                        bark_lines.append(f"📋 淘口令已备好(长按复制): {rebate_tpwd}")
                    bark_lines.append(f"🎯 方案: {scheme.get('name', '')}")
                    bark_body = "\n".join(bark_lines)
                    ok, err_msg = await self.bark_notifier.send(
                        bark_url_or_keys=bark_target,
                        title=product_title,
                        body=bark_body,
                        click_url=article_url,
                        icon_url=pic_url,
                        group=bark_group,
                        level=bark_level,
                        sound=bark_sound,
                        copy_text=rebate_tpwd,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "bark", "success" if ok else "failed", "" if ok else err_msg)
                    sent_any = sent_any or ok

                # 2. 钉钉机器人
                if dingtalk_webhook:
                    ok = await self.notifier.send_message(
                        webhook_url=dingtalk_webhook,
                        message=markdown_body,
                        secret=dingtalk_secret,
                        message_type="actionCard",
                        title=card_title,
                        single_title=primary_btn_label,
                        single_url=article_url or "https://www.smzdm.com",
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "dingtalk", "success" if ok else "failed", "" if ok else "send failed")
                    sent_any = sent_any or ok

                # 3. 公众号 - WxPusher
                if use_wxpusher:
                    ok = await self.wxpusher_notifier.send_markdown(
                        app_token=wxpusher_token,
                        title=card_title,
                        text=markdown_body,
                        uid=wxpusher_uid,
                        url=article_url,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "wxpusher", "success" if ok else "failed", "" if ok else "send failed")
                    sent_any = sent_any or ok

                # 4. 公众号 - PushPlus
                if use_pushplus:
                    ok, err_msg = await self.pushplus_notifier.send_markdown(
                        token=pushplus_token,
                        title=card_title,
                        content=markdown_body,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "pushplus", "success" if ok else "failed", "" if ok else err_msg)
                    sent_any = sent_any or ok

                # 5. 公众号 - 自有官方模板消息
                if use_wechat_mp:
                    ok, err_msg = await self.wx_cloud_notifier.send_mp_template(
                        appid=wechat_mp_appid,
                        secret=wechat_mp_secret,
                        template_id=wechat_mp_tpl_id,
                        openids=wechat_mp_openids,
                        context=context,
                        click_url=article_url,
                        data_template_json=wechat_mp_data_tpl,
                        mini_appid=wechat_mp_mini_appid,
                        mini_page=wechat_mp_mini_page,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "wechat_mp", "success" if ok else "failed", "" if ok else err_msg)
                    sent_any = sent_any or ok

                # 5b. 飞书通知（应用直发优先，其次群自定义机器人 Webhook）
                if use_feishu:
                    feishu_md_lines = [
                        f"**{product_title}**",
                        f"**到手价**：{price_text}",
                        f"**渠道**：{mall}",
                    ]
                    if rebate_converted:
                        feishu_md_lines.append(f"**自购返利**：💸 {rebate_info or '已走我的返利'}")
                    elif direct_unwrapped:
                        feishu_md_lines.append("**直达链接**：🚀 已自动剥壳，点击下方按钮直达")
                    if rebate_tpwd:
                        feishu_md_lines.append(f"**淘口令**：`{rebate_tpwd}`")
                    if matched_kw:
                        feishu_md_lines.append(f"**命中词**：{matched_kw}")
                    if product_time:
                        feishu_md_lines.append(f"**发布时间**：{product_time}")
                    if len(direct_links) > 1:
                        feishu_md_lines.append("**更多直达入口**：")
                        for idx, dl in enumerate(direct_links, start=1):
                            p_name = plat_names.get(dl.get("platform", ""), "商品")
                            tag = "💸 返利" if dl.get("converted") else "🚀 直达"
                            dl_url = dl.get("url") or ""
                            dl_tpwd = dl.get("tpwd") or ""
                            if dl_url:
                                extra = f"（口令 `{dl_tpwd}`）" if dl_tpwd else ""
                                feishu_md_lines.append(f"{idx}. [{tag}·{p_name}]({dl_url}){extra}")
                            elif dl_tpwd:
                                feishu_md_lines.append(f"{idx}. {tag}·{p_name} 口令：`{dl_tpwd}`")
                    feishu_md = "\n".join(feishu_md_lines)
                    card_tpl = "orange" if rebate_converted else ("blue" if direct_unwrapped else "green")
                    if use_feishu_app:
                        ok, err_msg = await self.feishu_app_notifier.send_card(
                            app_id=feishu_app_id,
                            app_secret=feishu_app_secret,
                            chat_id=eff_feishu_chat_id,
                            title=card_title,
                            markdown=feishu_md,
                            url=article_url or "https://www.smzdm.com",
                            btn_text=primary_btn_label,
                            secondary_url=source_article_url,
                            secondary_btn_text="查看原线报",
                            template=card_tpl,
                        )
                    else:
                        ok, err_msg = await self.feishu_notifier.send_card(
                            webhook=eff_feishu_webhook,
                            secret=feishu_secret,
                            title=card_title,
                            markdown=feishu_md,
                            url=article_url or "https://www.smzdm.com",
                            btn_text=primary_btn_label,
                            secondary_url=source_article_url,
                            secondary_btn_text="查看原线报",
                            template=card_tpl,
                        )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "feishu", "success" if ok else "failed", "" if ok else err_msg)
                    sent_any = sent_any or ok

                # 6. 小程序 - 官方订阅消息
                if use_wx_mini:
                    ok, err_msg = await self.wx_cloud_notifier.send_mini_subscribe(
                        appid=wx_mini_appid,
                        secret=wx_mini_secret,
                        template_id=wx_mini_tpl_id,
                        openids=wx_mini_openids,
                        context=context,
                        page=wx_mini_page,
                        click_url=article_url,
                        data_template_json=wx_mini_data_tpl,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "wx_mini", "success" if ok else "failed", "" if ok else err_msg)
                    sent_any = sent_any or ok

                # 7. 小程序 - 自有云函数 / 后端 Webhook
                if use_custom_wh:
                    wh_payload = {
                        "event": "new_deal",
                        "sent_at": sent_time,
                        "scheme": {
                            "id": scheme["id"],
                            "name": scheme.get("name", ""),
                            "category": scheme.get("category", "custom"),
                        },
                        "deal": {
                            **context,
                            "url": article_url,
                            "source_url": source_article_url,
                            "direct_links": direct_links,
                            "image_url": pic_url,
                        },
                    }
                    ok, err_msg = await self.custom_webhook_notifier.send_event(
                        webhook_url=custom_wh_url,
                        payload=wh_payload,
                        secret=custom_wh_secret,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "custom_webhook", "success" if ok else "failed", "" if ok else err_msg)
                    sent_any = sent_any or ok

                # 8. 本地微信桥接（兼容保留）
                if use_local_wechat:
                    wechat_image_path = await self.get_wechat_image_path(pic_url) if pic_url else ""
                    wechat_text = "\n".join(filter(None, [
                        product_title,
                        f"价格: {price_text}",
                        f"渠道: {mall}",
                        f"时间: {product_time}",
                        f"链接: {article_url}" if article_url else "",
                    ]))
                    ok = await self.wechat_notifier.send_message(
                        conversation_id=str(scheme.get("wechat_targets") or ""),
                        text=wechat_text,
                        media_path=wechat_image_path,
                    )
                    if db_id:
                        self.db.add_notification_log(scheme["id"], db_id, "wechat", "success" if ok else "failed", "" if ok else "send failed")
                    sent_any = sent_any or ok

                if sent_any and db_id:
                    self.db.mark_as_notified(db_id)

                await asyncio.sleep(0.5)
            except Exception as exc:
                logger.error("单条商品通知发送异常: %s", exc)

    async def start_monitoring(self):
        """启动所有激活方案的后台轮询任务。"""
        self.running = True
        self.keyword_semaphore = asyncio.Semaphore(self.max_concurrency)
        logger.info("好价与羊毛监控引擎已启动")

        schemes = self.db.get_schemes()
        active_schemes = [s for s in schemes if s["is_active"]]

        if not active_schemes:
            logger.info("当前暂无启用的监控方案")
            self.running = False
            return

        for scheme in active_schemes:
            task = asyncio.create_task(self.monitor_scheme(scheme["id"]))
            self.tasks[scheme["id"]] = task
            logger.info("已挂载监控方案: %s", scheme["name"])

        try:
            while self.running and self.tasks:
                done, _pending = await asyncio.wait(
                    self.tasks.values(),
                    timeout=1.0,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in done:
                    for scheme_id, scheme_task in list(self.tasks.items()):
                        if scheme_task == task:
                            self.tasks.pop(scheme_id, None)
                            break
                if not self.running:
                    break
        finally:
            await self.stop_monitoring()

    async def stop_monitoring(self):
        """幂等停止所有监控任务并释放连接池。"""
        if not self.running and not self.tasks:
            return
        self.running = False
        logger.info("正在停止监控引擎...")

        for task in self.tasks.values():
            task.cancel()

        if self.tasks:
            await asyncio.gather(*self.tasks.values(), return_exceptions=True)

        self.tasks.clear()
        await self.notifier.close()
        await self.bark_notifier.close()
        await self.pushplus_notifier.close()
        await self.wx_cloud_notifier.close()
        await self.feishu_notifier.close()
        await self.feishu_app_notifier.close()
        await self.custom_webhook_notifier.close()
        await self.wxpusher_notifier.close()
        await self.wechat_notifier.close()
        await self.rebate_converter.close()
        await self.image_cache.close()
        logger.info("监控引擎已停止")

    async def restart_scheme(self, scheme_id: int):
        """重启单个监控方案任务。"""
        old_task = self.tasks.pop(scheme_id, None)
        if old_task and not old_task.done():
            old_task.cancel()
            await asyncio.gather(old_task, return_exceptions=True)

        scheme = self.db.get_scheme(scheme_id)
        if self.running and scheme and scheme.get("is_active"):
            task = asyncio.create_task(self.monitor_scheme(scheme_id))
            self.tasks[scheme_id] = task
            logger.info("已重启监控方案: %s", scheme["name"])

    def get_status(self) -> Dict[str, Any]:
        """返回监控运行状态快照。"""
        schemes = self.db.get_schemes()
        status: Dict[str, Any] = {
            "running": self.running,
            "total_schemes": len(schemes),
            "active_schemes": len([s for s in schemes if s["is_active"]]),
            "running_tasks": len(self.tasks),
            "schemes": [],
        }

        for scheme in schemes:
            status["schemes"].append({
                "id": scheme["id"],
                "name": scheme["name"],
                "category": scheme.get("category", "custom"),
                "is_active": scheme["is_active"],
                "is_running": scheme["id"] in self.tasks,
                "keywords_count": len(self.db.get_keywords(scheme["id"])),
                "notification_stats": self.db.get_notification_stats(scheme["id"]),
            })

        return status
