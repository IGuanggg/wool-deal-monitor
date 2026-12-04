#!/usr/bin/env python3
"""
线报聚合源抓取与母婴试用价格解析模块
支持：
1. 线报酷开放 API v1 (https://new.xianbao.fun/api/v1/search & /api/v1/feed)
2. 自定义 RSS 2.0 / Atom 订阅源（如自建 RSSHub、羊毛频道 RSS）
3. 面向母婴试用场景的标题价格提取与必含词/排除词过滤
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from datetime import datetime
from html import unescape
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

import aiohttp

logger = logging.getLogger(__name__)

# 匹配线报标题中的真实人民币价格，避免把“24片”“80抽”“50ml”“L码”误判为价格
_FREE_PATTERNS = re.compile(r"(?:(?<![\d.])0元(?:领|包邮|试用)|免费领|零元领|白嫖)")
_PRICE_PATTERNS = [
    # 明确前缀词：到手1.9 / 实付0.01 / 券后5.9 / 拍下2.9
    re.compile(r"(?:到手价?|实付|拍下|券后|折合|神价|白菜价?|仅需|特价|试用价)\s*[¥￥]?\s*(\d+(?:\.\d{1,2})?)"),
    # 明确货币符号：¥1.9 / ￥0.01
    re.compile(r"[¥￥]\s*(\d+(?:\.\d{1,2})?)(?![\d.]|\s*(?:折|片|抽|包|罐|克|ml|ML|g|G))"),
    # 明确后缀单位：1.9元 / 0.01包邮 / 4.9块
    re.compile(r"(?<![A-Za-z0-9.])(\d+(?:\.\d{1,2})?)\s*(?:元|块|R|r|包邮)(?!\s*(?:券|红包|津贴|猫超卡|立减金))"),
]


def strip_html(value: Any) -> str:
    if value is None:
        return ""
    text = unescape(re.sub(r"<[^>]+>", " ", str(value)))
    return re.sub(r"\s+", " ", text).strip()


def extract_price_from_text(text: str) -> Optional[float]:
    """从线报标题或描述中提取促销到手价；无法判断时返回 None。"""
    cleaned = strip_html(text)
    if not cleaned:
        return None
    cleaned = re.sub(r"满\s*\d+(?:\.\d+)?\s*元(?:可)?(?:免费领|赠送?|送)", "赠品", cleaned)
    if _FREE_PATTERNS.search(cleaned) and not re.search(r"满\s*\d|赠品|赠送", cleaned):
        return 0.0

    candidates: List[float] = []
    for pattern in _PRICE_PATTERNS:
        for match in pattern.finditer(cleaned):
            try:
                val = float(match.group(1))
                if 0.0 <= val <= 99999:
                    candidates.append(val)
            except ValueError:
                continue
        if candidates:
            # 优先返回第一个高置信度规则组中的最低到手价（如“领10元券，到手1.9元”）
            return min(candidates)
    return None


def parse_deal_price(price_field: Any, title_fallback: str = "") -> Optional[float]:
    """优先解析独立价格字段，若为空则回退从标题提取。"""
    raw_price = strip_html(price_field)
    if raw_price and raw_price not in {"未知", "价格未知", "暂无报价", "-"}:
        if raw_price in {"免费", "0元"}:
            return 0.0
        extracted = extract_price_from_text(raw_price)
        if extracted is not None:
            return extracted
        if re.fullmatch(r"\d+(?:\.\d+)?", raw_price):
            return float(raw_price)
    if title_fallback:
        return extract_price_from_text(title_fallback)
    return None


def split_rule_words(raw: str) -> List[str]:
    """将 '试用|体验装,U先' 拆分为词列表。"""
    if not raw:
        return []
    parts = re.split(r"[|,，；;\n]+", str(raw))
    return [p.strip().lower() for p in parts if p and p.strip()]


def matches_text_rules(
    title: str,
    must_contain: str = "",
    exclude_words: str = "",
) -> bool:
    """检查商品标题是否满足必含词（OR 关系：命中任一即可）和排除词（黑名单）。"""
    haystack = strip_html(title).lower()
    if not haystack:
        return False

    excludes = split_rule_words(exclude_words)
    if any(word in haystack for word in excludes):
        return False

    musts = split_rule_words(must_contain)
    if musts and not any(word in haystack for word in musts):
        return False

    return True


def matches_keyword_query(title: str, keyword: str) -> bool:
    """用于通用 RSS 源的本地关键词匹配：空格分隔的词需全部出现，'|' 分隔视为任一出现。"""
    haystack = strip_html(title).lower()
    query = (keyword or "").strip().lower()
    if not query:
        return True
    or_groups = [g.strip() for g in query.split("|") if g.strip()]
    for group in or_groups:
        tokens = [t for t in re.split(r"\s+", group) if t]
        if tokens and all(tok in haystack for tok in tokens):
            return True
    return False


class XianbaoAggregator:
    """线报酷开放 API + 自定义 RSS/Atom 聚合抓取器。"""

    def __init__(self) -> None:
        self._rate_lock = asyncio.Lock()
        self._last_request_ts = 0.0

    async def _throttle(self, min_interval: float = 1.1) -> None:
        """遵守线报酷每分钟 60 次限流，控制并发请求节奏。"""
        async with self._rate_lock:
            now = asyncio.get_running_loop().time()
            wait_seconds = min_interval - (now - self._last_request_ts)
            if wait_seconds > 0:
                await asyncio.sleep(wait_seconds)
            self._last_request_ts = asyncio.get_running_loop().time()

    def _normalize_xianbao_item(self, item: Dict[str, Any], base_url: str) -> Optional[Dict[str, Any]]:
        title = strip_html(
            item.get("title")
            or item.get("shorttitle")
            or item.get("content")
            or item.get("name")
        )
        if not title:
            return None

        raw_id = str(
            item.get("id")
            or item.get("aid")
            or item.get("article_id")
            or ""
        ).strip()

        raw_url = str(
            item.get("url")
            or item.get("shorturl")
            or item.get("link")
            or item.get("yuanwen")
            or ""
        ).strip()
        if raw_url and not raw_url.startswith(("http://", "https://")):
            raw_url = urljoin(base_url.rstrip("/") + "/", raw_url.lstrip("/"))
        elif not raw_url and raw_id:
            raw_url = f"{base_url.rstrip('/')}/{raw_id}.html"

        if not raw_id:
            digest = hashlib.sha1(f"{title}|{raw_url}".encode("utf-8")).hexdigest()[:16]
            raw_id = digest

        cate = strip_html(
            item.get("catename")
            or item.get("cate_name")
            or item.get("cate")
            or item.get("source")
            or item.get("platform")
            or ""
        )
        mall = f"线报酷·{cate}" if cate else "线报酷"

        raw_price = item.get("price")
        if raw_price in (None, ""):
            raw_price = item.get("article_price")
        parsed_price = parse_deal_price(raw_price, title)
        if strip_html(raw_price):
            price_display = strip_html(raw_price)
        elif parsed_price is not None:
            price_display = "免费领" if parsed_price == 0 else f"约 ¥{parsed_price:g}"
        else:
            price_display = "见线报详情"

        pub_time = strip_html(
            item.get("datetime")
            or item.get("shijian")
            or item.get("pub_time")
            or item.get("created_at")
            or item.get("time")
            or ""
        )
        if pub_time and re.fullmatch(r"\d{10,13}", pub_time):
            ts = int(pub_time)
            if ts > 10_000_000_000:
                ts //= 1000
            pub_time = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")

        pic = strip_html(item.get("pic") or item.get("image") or item.get("thumb") or "")
        raw_content = unescape(
            " ".join(
                str(item.get(k) or "")
                for k in ("content", "yuanwen", "html", "shorturl", "desc")
            )
        ).strip()

        return {
            "article_id": f"xb_{raw_id}",
            "article_title": title,
            "raw_content": raw_content[:4000],
            "article_price": price_display,
            "parsed_price": parsed_price,
            "article_mall": mall,
            "article_url": raw_url,
            "article_format_date": pub_time or datetime.now().strftime("%Y-%m-%d %H:%M"),
            "article_pic": pic,
            "source": "xianbao",
        }

    async def fetch_xianbao_search(
        self,
        session: aiohttp.ClientSession,
        keyword: str,
        base_url: str = "https://new.xianbao.fun",
        price_min: float = 0,
        price_max: float = 999999,
        limit: int = 20,
        raise_on_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """调用线报酷 /api/v1/search 按关键词检索最新线报。"""
        base = (base_url or "https://new.xianbao.fun").strip().rstrip("/")
        search_url = f"{base}/api/v1/search"
        params: Dict[str, Any] = {"q": keyword}
        if price_min > 0:
            params["mip"] = price_min
        if 0 < price_max < 999999:
            params["mxp"] = price_max

        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; BabyWoolMonitor/2.1)",
            "Accept": "application/json, text/plain, */*",
        }

        await self._throttle()
        try:
            async with session.get(search_url, params=params, headers=headers) as resp:
                if resp.status == 429:
                    retry_after = float(resp.headers.get("Retry-After", "3"))
                    logger.warning("线报酷触发限流 (429)，等待 %.1fs", retry_after)
                    await asyncio.sleep(min(retry_after, 10.0))
                    if raise_on_error:
                        raise RuntimeError("HTTP 429 触发限流")
                    return []
                if resp.status != 200:
                    logger.warning("线报酷请求返回 HTTP %s: %s", resp.status, search_url)
                    if raise_on_error:
                        raise RuntimeError(f"HTTP {resp.status}")
                    return []

                payload = await resp.json(content_type=None)
                raw_data = payload.get("data") if isinstance(payload, dict) else payload
                rows: List[Dict[str, Any]] = []
                if isinstance(raw_data, list):
                    rows = raw_data
                elif isinstance(raw_data, dict):
                    for key in ("items", "list", "rows", "articles"):
                        if isinstance(raw_data.get(key), list):
                            rows = raw_data[key]
                            break

                normalized: List[Dict[str, Any]] = []
                for row in rows[:limit]:
                    if isinstance(row, dict):
                        item = self._normalize_xianbao_item(row, base)
                        if item:
                            normalized.append(item)
                return normalized
        except Exception as exc:
            logger.warning("拉取线报酷关键词 '%s' 异常: %s", keyword, exc)
            if raise_on_error:
                raise
            return []

    def _parse_rss_xml(self, xml_text: str, feed_url: str) -> List[Dict[str, Any]]:
        """解析 RSS 2.0 或 Atom XML 文本。"""
        items: List[Dict[str, Any]] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            logger.warning("RSS XML 解析失败 (%s): %s", feed_url, exc)
            return []

        channel_title = ""
        channel = root.find("channel")
        if channel is not None:
            channel_title = strip_html(channel.findtext("title") or "")
            for elem in channel.findall("item"):
                title = strip_html(elem.findtext("title") or "")
                link = strip_html(elem.findtext("link") or "")
                guid = strip_html(elem.findtext("guid") or link or title)
                desc = strip_html(elem.findtext("description") or "")
                pub_date = strip_html(elem.findtext("pubDate") or "")
                if not title:
                    continue
                digest = hashlib.sha1(guid.encode("utf-8")).hexdigest()[:16]
                parsed_price = extract_price_from_text(f"{title} {desc}")
                price_display = (
                    "免费领" if parsed_price == 0
                    else (f"约 ¥{parsed_price:g}" if parsed_price is not None else "见详情")
                )
                items.append({
                    "article_id": f"rss_{digest}",
                    "article_title": title,
                    "article_price": price_display,
                    "parsed_price": parsed_price,
                    "article_mall": f"RSS·{channel_title[:12]}" if channel_title else "RSS订阅",
                    "article_url": link,
                    "article_format_date": pub_date[:25] if pub_date else datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "article_pic": "",
                    "source": "rss",
                })
            return items

        # Atom 格式支持
        atom_ns = "{http://www.w3.org/2005/Atom}"
        feed_title = strip_html(root.findtext(f"{atom_ns}title") or root.findtext("title") or "")
        entries = root.findall(f"{atom_ns}entry") or root.findall("entry")
        for entry in entries:
            title = strip_html(entry.findtext(f"{atom_ns}title") or entry.findtext("title") or "")
            if not title:
                continue
            link = ""
            for link_el in entry.findall(f"{atom_ns}link") + entry.findall("link"):
                href = link_el.attrib.get("href", "").strip()
                if href:
                    link = href
                    break
            entry_id = strip_html(entry.findtext(f"{atom_ns}id") or entry.findtext("id") or link or title)
            summary = strip_html(
                entry.findtext(f"{atom_ns}summary")
                or entry.findtext(f"{atom_ns}content")
                or entry.findtext("summary")
                or ""
            )
            updated = strip_html(
                entry.findtext(f"{atom_ns}updated")
                or entry.findtext(f"{atom_ns}published")
                or entry.findtext("updated")
                or ""
            )
            digest = hashlib.sha1(entry_id.encode("utf-8")).hexdigest()[:16]
            parsed_price = extract_price_from_text(f"{title} {summary}")
            price_display = (
                "免费领" if parsed_price == 0
                else (f"约 ¥{parsed_price:g}" if parsed_price is not None else "见详情")
            )
            items.append({
                "article_id": f"rss_{digest}",
                "article_title": title,
                "article_price": price_display,
                "parsed_price": parsed_price,
                "article_mall": f"RSS·{feed_title[:12]}" if feed_title else "RSS订阅",
                "article_url": link,
                "article_format_date": updated[:19].replace("T", " ") if updated else datetime.now().strftime("%Y-%m-%d %H:%M"),
                "article_pic": "",
                "source": "rss",
            })
        return items

    async def fetch_custom_rss(
        self,
        session: aiohttp.ClientSession,
        rss_urls: List[str],
        keyword: str,
        raise_on_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """拉取自定义 RSS 列表并按关键词筛选。"""
        matched: List[Dict[str, Any]] = []
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; BabyWoolMonitor/2.1)",
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        }
        success_count = 0
        errors: List[str] = []
        for raw_url in rss_urls:
            url = (raw_url or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        logger.warning("RSS 源返回 HTTP %s: %s", resp.status, url)
                        errors.append(f"HTTP {resp.status}")
                        continue
                    xml_text = await resp.text(errors="ignore")
                    entries = self._parse_rss_xml(xml_text, url)
                    success_count += 1
                    for item in entries:
                        if matches_keyword_query(item["article_title"], keyword):
                            matched.append(item)
            except Exception as exc:
                logger.warning("拉取自定义 RSS 源异常 (%s): %s", url, exc)
                errors.append(str(exc))
        if raise_on_error and success_count == 0 and errors:
            raise RuntimeError("; ".join(errors[:2]))
        return matched
