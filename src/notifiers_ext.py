#!/usr/bin/env python3
"""
扩展多渠道消息推送模块
支持：
1. Bark (iOS 极速推送，点击直接打开商品/领券链接，支持多设备 Key)
2. PushPlus (微信公众号免开发推送)
3. 微信公众号官方模板消息 (cgi-bin/message/template/send，支持跳链接或跳关联小程序)
4. 微信小程序官方订阅消息 (cgi-bin/message/subscribe/send，自动按微信字段前缀截断防 47003 报错)
5. 自定义小程序云函数 / 业务后端 Webhook (带 HMAC-SHA256 签名，输出结构化好价 JSON)
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

logger = logging.getLogger(__name__)


def _split_multi(raw: str) -> List[str]:
    if not raw:
        return []
    return [item.strip() for item in re.split(r"[,，;\n\s]+", str(raw)) if item and item.strip()]


def _format_wx_subscribe_value(field_key: str, raw_val: str, price_num: Optional[float] = None) -> str:
    """
    严格遵守微信小程序订阅消息参数长度与格式规范（避免 errcode 47003）：
    - thing*: 20个以内字符
    - phrase*: 5个以内汉字
    - name*: 10个以内字符
    - amount*: 币种符号+纯数字金额
    - character_string*: 32位以内数字字母符号
    - time* / date*: 标准时间字符串
    """
    key_lower = (field_key or "").lower()
    text = re.sub(r"\s+", " ", str(raw_val or "")).strip()

    if key_lower.startswith("amount"):
        if price_num is not None:
            return f"¥{price_num:.2f}"
        nums = re.findall(r"\d+(?:\.\d{1,2})?", text)
        return f"¥{nums[0]}" if nums else "¥0.01"

    if key_lower.startswith("number"):
        nums = re.findall(r"\d+(?:\.\d+)?", text)
        return nums[0] if nums else "1"

    if key_lower.startswith(("time", "date")):
        if re.match(r"^\d{4}-\d{2}-\d{2}", text):
            return text[:19]
        return datetime.now().strftime("%Y-%m-%d %H:%M")

    if key_lower.startswith("phrase"):
        # 仅保留中英文并截断至 5 个字符
        zh_only = re.sub(r"[^\u4e00-\u9fa5A-Za-z]", "", text)
        return (zh_only or "好价提醒")[:5]

    if key_lower.startswith("name"):
        cleaned = re.sub(r"[\d]", "", text).strip() or "精选商城"
        return cleaned[:10]

    if key_lower.startswith("character_string"):
        ascii_val = re.sub(r"[^A-Za-z0-9_.\-/]", "", text) or "DEAL001"
        return ascii_val[:32]

    # 默认按 thing* 处理：最长 20 个字符
    if len(text) > 20:
        return text[:19] + "…"
    return text or "好价上新"


def _render_template_placeholders(template_str: str, context: Dict[str, Any]) -> str:
    result = template_str
    for k, v in context.items():
        result = result.replace(f"{{{k}}}", str(v if v is not None else ""))
    return result


class BarkNotifier:
    """iOS Bark 推送客户端"""

    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        return self._session

    @staticmethod
    def normalize_endpoints(bark_url_or_keys: str) -> List[str]:
        endpoints: List[str] = []
        for item in _split_multi(bark_url_or_keys):
            if item.startswith(("http://", "https://")):
                parsed = urllib.parse.urlparse(item)
                path_parts = [p for p in parsed.path.split("/") if p]
                if path_parts:
                    # 保留第一段 device_key（兼容 https://api.day.app/KEY/ 形式）
                    endpoints.append(f"{parsed.scheme}://{parsed.netloc}/{path_parts[0]}")
                else:
                    endpoints.append(item.rstrip("/"))
            else:
                endpoints.append(f"https://api.day.app/{item.strip('/')}")
        return endpoints

    async def send(
        self,
        bark_url_or_keys: str,
        title: str,
        body: str,
        click_url: str = "",
        icon_url: str = "",
        group: str = "好价羊毛监控",
        level: str = "timeSensitive",
        sound: str = "",
        copy_text: str = "",
    ) -> Tuple[bool, str]:
        endpoints = self.normalize_endpoints(bark_url_or_keys)
        if not endpoints:
            return False, "未配置 Bark Key 或 URL"

        session = await self._get_session()
        ok_count = 0
        errors: List[str] = []

        for endpoint in endpoints:
            payload: Dict[str, Any] = {
                "title": title[:80],
                "body": body[:500],
                "group": group or "好价羊毛监控",
            }
            if level:
                payload["level"] = level
            if click_url:
                payload["url"] = click_url
            if icon_url and icon_url.startswith(("http://", "https://")):
                payload["icon"] = icon_url
            if sound:
                payload["sound"] = sound
            if copy_text:
                payload["copy"] = copy_text

            try:
                async with session.post(endpoint, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status == 200 and (not isinstance(data, dict) or data.get("code", 200) == 200):
                        ok_count += 1
                    else:
                        msg = data.get("message") if isinstance(data, dict) else f"HTTP {resp.status}"
                        errors.append(str(msg))
            except Exception as exc:
                errors.append(str(exc))

        if ok_count > 0:
            return True, f"Bark 推送成功 ({ok_count}/{len(endpoints)})"
        return False, f"Bark 推送失败: {'; '.join(errors)}"

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()


class PushPlusNotifier:
    """PushPlus 微信公众号推送客户端"""

    API_URL = "https://www.pushplus.plus/send"

    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        return self._session

    async def send_markdown(self, token: str, title: str, content: str) -> Tuple[bool, str]:
        token = (token or "").strip()
        if not token:
            return False, "未填写 PushPlus Token"
        payload = {
            "token": token,
            "title": title[:90],
            "content": content,
            "template": "markdown",
        }
        try:
            session = await self._get_session()
            async with session.post(self.API_URL, json=payload) as resp:
                data = await resp.json(content_type=None)
                if isinstance(data, dict) and data.get("code") == 200:
                    return True, "PushPlus 公众号推送成功"
                msg = data.get("msg") if isinstance(data, dict) else f"HTTP {resp.status}"
                return False, f"PushPlus 失败: {msg}"
        except Exception as exc:
            return False, f"PushPlus 请求异常: {exc}"

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()


class WeChatCloudAPINotifier:
    """
    微信官方服务端 API 客户端（支持自有微信公众号模板消息 & 自有微信小程序订阅消息）
    自带 AccessToken 内存缓存与过期前自动续期。
    """

    TOKEN_URL = "https://api.weixin.qq.com/cgi-bin/token"
    MP_TEMPLATE_SEND_URL = "https://api.weixin.qq.com/cgi-bin/message/template/send"
    MINI_SUBSCRIBE_SEND_URL = "https://api.weixin.qq.com/cgi-bin/message/subscribe/send"

    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None
        self._token_cache: Dict[str, Tuple[str, float]] = {}

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        return self._session

    async def get_access_token(self, appid: str, secret: str) -> Tuple[Optional[str], str]:
        appid = (appid or "").strip()
        secret = (secret or "").strip()
        if not appid or not secret:
            return None, "缺少 AppID 或 AppSecret"

        cache_key = f"{appid}:{hashlib.sha1(secret.encode('utf-8')).hexdigest()[:8]}"
        cached = self._token_cache.get(cache_key)
        now = time.time()
        if cached and cached[1] > now + 180:
            return cached[0], ""

        session = await self._get_session()
        params = {
            "grant_type": "client_credential",
            "appid": appid,
            "secret": secret,
        }
        try:
            async with session.get(self.TOKEN_URL, params=params) as resp:
                data = await resp.json(content_type=None)
                token = data.get("access_token") if isinstance(data, dict) else None
                if token:
                    expires_in = int(data.get("expires_in", 7200))
                    self._token_cache[cache_key] = (token, now + expires_in)
                    return token, ""
                errmsg = data.get("errmsg", f"HTTP {resp.status}") if isinstance(data, dict) else f"HTTP {resp.status}"
                return None, f"获取微信 AccessToken 失败: {errmsg}"
        except Exception as exc:
            return None, f"请求微信 AccessToken 异常: {exc}"

    async def send_mp_template(
        self,
        appid: str,
        secret: str,
        template_id: str,
        openids: str,
        context: Dict[str, Any],
        click_url: str = "",
        data_template_json: str = "",
        mini_appid: str = "",
        mini_page: str = "",
    ) -> Tuple[bool, str]:
        """发送微信公众号模板消息，支持点击打开 H5 商品链接或直接拉起关联小程序。"""
        users = _split_multi(openids)
        template_id = (template_id or "").strip()
        if not template_id or not users:
            return False, "缺少公众号模板 ID 或接收人 OpenID"

        access_token, err = await self.get_access_token(appid, secret)
        if not access_token:
            return False, err

        # 构建模板 data 字段
        data_payload: Dict[str, Dict[str, str]] = {}
        if data_template_json and data_template_json.strip():
            try:
                raw_map = json.loads(data_template_json)
                if isinstance(raw_map, dict):
                    for k, v in raw_map.items():
                        val_str = v.get("value", "") if isinstance(v, dict) else str(v)
                        rendered = _render_template_placeholders(val_str, context)
                        data_payload[k] = {"value": rendered[:120]}
            except json.JSONDecodeError as exc:
                return False, f"公众号模板 JSON 格式有误: {exc}"

        if not data_payload:
            # 默认同时填充测试号常用键与服务号类目模板常见键
            title_val = str(context.get("title", "发现新好价"))
            price_val = str(context.get("price", ""))
            mall_val = str(context.get("mall", ""))
            time_val = str(context.get("time", datetime.now().strftime("%Y-%m-%d %H:%M")))
            scheme_val = str(context.get("scheme", "好价监控"))
            data_payload = {
                "first": {"value": f"【{scheme_val}】发现新线报！"},
                "keyword1": {"value": title_val[:60]},
                "keyword2": {"value": price_val[:30]},
                "keyword3": {"value": mall_val[:30]},
                "keyword4": {"value": time_val},
                "remark": {"value": "点击卡片立即查看并领券下单"},
                "thing1": {"value": _format_wx_subscribe_value("thing1", title_val)},
                "amount2": {"value": _format_wx_subscribe_value("amount2", price_val, context.get("price_num"))},
                "thing3": {"value": _format_wx_subscribe_value("thing3", mall_val)},
                "time4": {"value": _format_wx_subscribe_value("time4", time_val)},
            }

        session = await self._get_session()
        send_url = f"{self.MP_TEMPLATE_SEND_URL}?access_token={access_token}"
        ok_count = 0
        errors: List[str] = []

        for openid in users:
            body: Dict[str, Any] = {
                "touser": openid,
                "template_id": template_id,
                "data": data_payload,
            }
            if click_url:
                body["url"] = click_url
            if mini_appid and mini_appid.strip():
                rendered_page = _render_template_placeholders(
                    mini_page or "pages/index/index",
                    {
                        **context,
                        "url": urllib.parse.quote(click_url, safe=""),
                    },
                )
                body["miniprogram"] = {
                    "appid": mini_appid.strip(),
                    "pagepath": rendered_page,
                }
            try:
                async with session.post(send_url, json=body) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("errcode") == 0:
                        ok_count += 1
                    else:
                        errors.append(str(res.get("errmsg", res)))
            except Exception as exc:
                errors.append(str(exc))

        if ok_count > 0:
            return True, f"微信公众号模板消息发送成功 ({ok_count}/{len(users)})"
        return False, f"微信公众号发送失败: {'; '.join(errors)}"

    async def send_mini_subscribe(
        self,
        appid: str,
        secret: str,
        template_id: str,
        openids: str,
        context: Dict[str, Any],
        page: str = "pages/index/index",
        click_url: str = "",
        data_template_json: str = "",
    ) -> Tuple[bool, str]:
        """发送微信小程序官方订阅消息 (subscribeMessage.send)。"""
        users = _split_multi(openids)
        template_id = (template_id or "").strip()
        if not template_id or not users:
            return False, "缺少小程序订阅模板 ID 或接收用户 OpenID"

        access_token, err = await self.get_access_token(appid, secret)
        if not access_token:
            return False, err

        # 构建小程序订阅消息字段（必须严格贴合模板变量名与类型长度）
        raw_fields: Dict[str, str] = {}
        if data_template_json and data_template_json.strip():
            try:
                parsed = json.loads(data_template_json)
                if isinstance(parsed, dict):
                    for k, v in parsed.items():
                        raw_fields[k] = v.get("value", "") if isinstance(v, dict) else str(v)
            except json.JSONDecodeError as exc:
                return False, f"小程序 data 模板 JSON 格式有误: {exc}"

        if not raw_fields:
            raw_fields = {
                "thing1": "{title}",
                "amount2": "{price}",
                "thing3": "{mall}",
                "time4": "{time}",
            }

        data_payload: Dict[str, Dict[str, str]] = {}
        for field_key, tpl_val in raw_fields.items():
            rendered = _render_template_placeholders(tpl_val, context)
            formatted = _format_wx_subscribe_value(field_key, rendered, context.get("price_num"))
            data_payload[field_key] = {"value": formatted}

        rendered_page = _render_template_placeholders(
            page or "pages/index/index",
            {
                **context,
                "url": urllib.parse.quote(click_url, safe=""),
            },
        )

        session = await self._get_session()
        send_url = f"{self.MINI_SUBSCRIBE_SEND_URL}?access_token={access_token}"
        ok_count = 0
        errors: List[str] = []

        for openid in users:
            body: Dict[str, Any] = {
                "touser": openid,
                "template_id": template_id,
                "page": rendered_page,
                "data": data_payload,
            }
            try:
                async with session.post(send_url, json=body) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("errcode") == 0:
                        ok_count += 1
                    else:
                        errors.append(str(res.get("errmsg", res)))
            except Exception as exc:
                errors.append(str(exc))

        if ok_count > 0:
            return True, f"微信小程序订阅消息发送成功 ({ok_count}/{len(users)})"
        return False, f"微信小程序订阅消息失败: {'; '.join(errors)}"

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()


class CustomWebhookNotifier:
    """
    面向自有小程序云开发 / 自建业务后端的结构化 JSON Webhook 推送器。
    以后开发自己的小程序时，云函数可直接接收此 JSON 入库并批量分发订阅消息。
    """

    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        return self._session

    async def send_event(
        self,
        webhook_url: str,
        payload: Dict[str, Any],
        secret: str = "",
    ) -> Tuple[bool, str]:
        url = (webhook_url or "").strip()
        if not url.startswith(("http://", "https://")):
            return False, "未填写有效的 Webhook URL"

        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        ts = str(int(time.time()))
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "X-Monitor-Timestamp": ts,
        }
        if secret and secret.strip():
            sig_input = f"{ts}.{body_bytes.decode('utf-8')}".encode("utf-8")
            digest = hmac.new(secret.strip().encode("utf-8"), sig_input, hashlib.sha256).hexdigest()
            headers["X-Monitor-Signature"] = f"sha256={digest}"

        try:
            session = await self._get_session()
            async with session.post(url, data=body_bytes, headers=headers) as resp:
                if 200 <= resp.status < 300:
                    return True, f"Webhook 回调成功 (HTTP {resp.status})"
                text = (await resp.text(errors="ignore"))[:160]
                return False, f"Webhook 返回 HTTP {resp.status}: {text}"
        except Exception as exc:
            return False, f"Webhook 请求异常: {exc}"

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
