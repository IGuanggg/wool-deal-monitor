#!/usr/bin/env python3
"""
线报屋（hxm5.com）推送线报抓取器。

hxm5 的 /api 有两道门槛，缺一个都只会拿到 {"code":404} 或直接超时：

1. **请求签名**：前端 `window.jsonGuardBody` 会给表单加两个字段
   - `jt = floor(now_ms / 180000)`（3 分钟一档的时间窗）
   - `jx = base36(FNV1a32("/api|" + 参数串 + "|hxm5-json-guard-v1"))`
   参数串是除 jx 外的全部字段，按前端构造顺序拼接。

2. **网络可达性**：该站对中国大陆机房 IP 直接丢包（广州腾讯云 443 超时，
   家宽/海外正常），所以默认走一台可达的中转地址透传，配合共享密钥。
"""

from __future__ import annotations

import html as html_lib
import logging
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlencode

import aiohttp

from .xianbao_crawler import parse_deal_price, strip_html

_HREF_RE = re.compile(r"""href\s*=\s*['"](https?://[^'"]+)['"]""", re.IGNORECASE)
_RAW_URL_RE = re.compile(r"https?://[^\s<>\"'()（）【】\[\]]+")

logger = logging.getLogger(__name__)

GUARD_SALT = "hxm5-json-guard-v1"
DEFAULT_BASE_URL = "http://127.0.0.1:15900"
SITE_ORIGIN = "https://www.hxm5.com"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)

_BASE36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def _base36(value: int) -> str:
    if value == 0:
        return "0"
    out = ""
    while value:
        value, rem = divmod(value, 36)
        out = _BASE36[rem] + out
    return out


def build_guard_body(params: List[tuple]) -> str:
    """复刻前端 jsonGuardBody：追加 jt/jx 签名，返回表单编码后的请求体。"""
    fields = list(params)
    fields.append(("jt", str(int(time.time() * 1000) // 180000)))
    payload = "/api|" + urlencode(fields) + "|" + GUARD_SALT
    digest = 2166136261
    for ch in payload:
        digest ^= ord(ch)
        digest = (digest * 16777619) & 0xFFFFFFFF
    fields.append(("jx", _base36(digest)))
    return urlencode(fields)


class Hxm5Crawler:
    """线报屋搜索接口客户端（关键词检索，按 ID 去重）。"""

    def __init__(self, base_url: str = "", relay_key: str = "") -> None:
        self.base_url = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
        self.relay_key = (relay_key or "").strip()

    def _headers(self) -> Dict[str, str]:
        headers = {
            "x-requested-with": "XMLHttpRequest",
            "x-hxm5-json": "1",
            "content-type": "application/x-www-form-urlencoded",
            "user-agent": USER_AGENT,
            "accept": "application/json, text/javascript, */*; q=0.01",
        }
        if self.relay_key:
            headers["X-Relay-Key"] = self.relay_key
        return headers

    async def _fetch_page(
        self,
        session: aiohttp.ClientSession,
        keyword: str,
        page: int,
        raise_on_error: bool = False,
    ) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api?search={quote(keyword)}&page={page}"
        body = build_guard_body(
            [
                ("r", "search"),
                ("keyword", keyword),
                ("page", str(page)),
                ("view", "cards"),
            ]
        )
        try:
            async with session.post(
                url,
                data=body,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=25),
            ) as resp:
                if resp.status != 200:
                    msg = f"HTTP {resp.status}"
                    logger.warning("线报屋搜索 %s (关键词=%s, 第%s页)", msg, keyword, page)
                    if raise_on_error:
                        raise RuntimeError(msg)
                    return []
                payload = await resp.json(content_type=None)
        except Exception as exc:  # noqa: BLE001
            logger.warning("线报屋搜索请求失败 (关键词=%s): %s", keyword, exc)
            if raise_on_error:
                raise
            return []

        if not isinstance(payload, dict) or payload.get("code") != 200:
            msg = f"接口返回异常: {str(payload)[:100]}"
            logger.warning("线报屋返回异常 (关键词=%s): %s", keyword, str(payload)[:120])
            if raise_on_error:
                raise RuntimeError(msg)
            return []
        rows = ((payload.get("data") or {}).get("list") or [])
        return rows if isinstance(rows, list) else []

    def _normalize(self, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        raw_html = html_lib.unescape(str(row.get("Content") or ""))
        title = strip_html(row.get("Title") or "")
        content = strip_html(raw_html)
        if not title and not content:
            return None
        if not title:
            title = content[:40]

        # 在 strip_html 剥掉 <a href> 之前先捞出正文里所有真实外链（京东/淘宝/拼多多/短链）
        extracted_links: List[str] = []
        for match in _HREF_RE.findall(raw_html) + _RAW_URL_RE.findall(raw_html):
            cleaned_u = match.strip().rstrip(".,;\"'）】>")
            if cleaned_u and cleaned_u not in extracted_links:
                extracted_links.append(cleaned_u)

        raw_id = str(row.get("ID") or "").strip()
        if not raw_id:
            return None

        parsed_price = parse_deal_price("", f"{title} {content}")
        if parsed_price is None:
            price_display = "见线报详情"
        elif parsed_price == 0:
            price_display = "免费领"
        else:
            price_display = f"约 ¥{parsed_price:g}"

        images = row.get("img") or []
        pic = ""
        if isinstance(images, list) and images:
            pic = strip_html(images[0])
        elif isinstance(images, str):
            pic = strip_html(images)

        nickname = strip_html(row.get("nick") or "")
        mall = f"线报屋·{nickname[:8]}" if nickname else "线报屋"

        pub_time = strip_html(row.get("time") or "")
        if not pub_time:
            pub_time = datetime.now().strftime("%Y-%m-%d %H:%M")

        return {
            "article_id": f"hxm5_{raw_id}",
            "article_title": title,
            "article_summary": content,
            "raw_content": raw_html[:4000],
            "extracted_links": extracted_links,
            "article_price": price_display,
            "parsed_price": parsed_price,
            "article_mall": mall,
            "article_url": f"{SITE_ORIGIN}/t/{raw_id}",
            "article_format_date": pub_time,
            "article_pic": pic,
            "source": "hxm5",
        }

    async def fetch_search(
        self,
        session: aiohttp.ClientSession,
        keyword: str,
        pages: int = 1,
        limit: int = 20,
        raise_on_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """按关键词检索线报屋，返回标准化后的线报列表。"""
        pages = max(1, min(int(pages or 1), 5))
        collected: List[Dict[str, Any]] = []
        seen = set()

        for page in range(1, pages + 1):
            rows = await self._fetch_page(
                session,
                keyword,
                page,
                raise_on_error=(raise_on_error and page == 1),
            )
            if not rows:
                break
            for row in rows:
                if not isinstance(row, dict):
                    continue
                item = self._normalize(row)
                if not item:
                    continue
                if item["article_id"] in seen:
                    continue
                seen.add(item["article_id"])
                collected.append(item)
            if len(collected) >= limit:
                break

        return collected[:limit]
