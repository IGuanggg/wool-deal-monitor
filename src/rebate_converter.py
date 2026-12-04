#!/usr/bin/env python3
"""
电商链接剥壳还原 & 自购高佣返利转链模块
工作流：
1. 剥壳还原 (LinkUnwrapper)：
   - 从什么值得买 (smzdm.com/p/... 或 go.smzdm.com) / 线报酷 (xianbao.fun/api/v1/article) 中提取底层真实的淘宝/天猫/京东/拼多多链接或淘口令
   - 对二跳短链 (u.jd.com / 3.cn / s.click.taobao.com / m.tb.cn) 解析 302 Location 或页面内跳转脚本，剥离原爆料人返利尾巴，还原纯净商品链接
2. 高佣转链 (RebateConverter)：
   - 支持【京东联盟官方直连】(jd.union.open.promotion.common.get / bysubunionid.get，官方零抽成)
   - 支持【折淘客聚合 API】(淘宝/天猫/淘口令 + 京东 UnionID 免审转链 + 拼多多)
   - 支持【订单侠万能高佣 API】(支持猫超/U先隐藏券搜索 + 京东自动配券 + 拼多多)
   - 支持【自定义转链 API】(可对接好单库、维易、大淘客或自建青龙返利服务)
   - 转链失败或非返利类平台（如品牌微信小程序）时平滑降级返回原链接，绝不丢单
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

logger = logging.getLogger(__name__)
_CST = timezone(timedelta(hours=8))

# 识别各大电商域名与淘口令正则
_HREF_URL_RE = re.compile(r"""href\s*=\s*['"](https?://[^'"]+)['"]""", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[^\s<>\"'()（）【】\[\]]+")
_TPWD_RE = re.compile(r"([￥¥$€£₴¢₰₳฿₪₫ƒ₲₭£₥₦₱〒₮₩₴₪៛₢ℳ₯₠₣₧《(][0-9A-Za-z]{8,14}[￥¥$€£₴¢₰₳฿₪₫ƒ₲₭£₥₦₱〒₮₩₴₪៛₢ℳ₯₠₣₧》)])")

_JD_HOSTS = ("jd.com", "3.cn", "jingxi.com", "jkcsjd.com", "yiyaojd.com")
_TB_HOSTS = ("taobao.com", "tmall.com", "tmall.hk", "tb.cn", "95095.com")
_PDD_HOSTS = ("yangkeduo.com", "pinduoduo.com")
_VIP_HOSTS = ("vip.com", "vipshop.com")
_HXM5_HOSTS = ("hxm5.com",)


def normalize_scheme_url(url: str) -> str:
    """将淘宝等接口常返回的 //s.click.taobao.com/... 补全为 https://..."""
    val = (url or "").strip()
    if val.startswith("//"):
        return "https:" + val
    return val


def extract_ecommerce_targets_from_text(raw_text: str) -> List[str]:
    """从任意 HTML 或纯文本中提取所有京东/淘宝/拼多多/唯品会链接与淘口令（去重保序）。"""
    if not raw_text:
        return []
    text = html.unescape(str(raw_text))
    found: List[str] = []

    for u in _HREF_URL_RE.findall(text) + _URL_RE.findall(text):
        cleaned = u.strip().rstrip(".,;\"'）】>")
        if not cleaned:
            continue
        if detect_ecommerce_platform(cleaned) in {"jd", "taobao", "pdd", "vip"}:
            if cleaned not in found:
                found.append(cleaned)

    for m in _TPWD_RE.finditer(text):
        tpwd = m.group(1).strip()
        if tpwd and tpwd not in found:
            found.append(tpwd)

    return found

_SMZDM_GO_RE = re.compile(r"https?://(?:go|link)\.smzdm\.com/[A-Za-z0-9_/\-]+")
_JS_REDIRECT_RE = [
    re.compile(r"""(?:hrl|url|jumpUrl|targetUrl|redirectUrl)\s*=\s*['"](https?://[^'"]+)['"]"""),
    re.compile(r"""location\.(?:href|replace)\(\s*['"](https?://[^'"]+)['"]\s*\)"""),
    re.compile(r"""location\.href\s*=\s*['"](https?://[^'"]+)['"]"""),
]
_JD_SKU_RE = re.compile(r"(?:item\.m?\.?jd\.com/(?:product/)?|sku=|wareId=)(\d{6,16})")
_TB_ID_RE = re.compile(r"[?&]id=(\d{8,16})")


def detect_ecommerce_platform(url_or_text: str) -> str:
    """识别链接或口令所属平台: jd | taobao | pdd | vip | smzdm | xianbao | unknown"""
    text = (url_or_text or "").strip()
    if not text:
        return "unknown"

    urls = _URL_RE.findall(text)
    for u in urls:
        host = (urllib.parse.urlparse(u).hostname or "").lower()
        if any(host == h or host.endswith("." + h) for h in _JD_HOSTS):
            return "jd"
        if any(host == h or host.endswith("." + h) for h in _TB_HOSTS):
            return "taobao"
        if any(host == h or host.endswith("." + h) for h in _PDD_HOSTS):
            return "pdd"
        if any(host == h or host.endswith("." + h) for h in _VIP_HOSTS):
            return "vip"
        if host.endswith("smzdm.com"):
            return "smzdm"
        if host.endswith(("xianbao.fun", "ixbk.net", "xianbaoku.net")):
            return "xianbao"
        if any(host == h or host.endswith("." + h) for h in _HXM5_HOSTS):
            return "hxm5"

    if _TPWD_RE.search(text):
        return "taobao"
    return "unknown"


def extract_clean_jd_item_url(url: str) -> str:
    """如果能提取出标准京东商品 SKU，还原为纯净 https://item.jd.com/{sku}.html 以剥离他人推广参数。"""
    match = _JD_SKU_RE.search(url or "")
    if match:
        return f"https://item.jd.com/{match.group(1)}.html"
    return url


def extract_taobao_item_id(url: str) -> str:
    match = _TB_ID_RE.search(url or "")
    return match.group(1) if match else ""


def _as_bool(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


def _deep_find_first(obj: Any, candidate_keys: Tuple[str, ...]) -> str:
    """在嵌套字典/列表中按优先级查找第一个非空字符串字段。"""
    if isinstance(obj, dict):
        for k in candidate_keys:
            val = obj.get(k)
            if isinstance(val, (str, int, float)) and str(val).strip():
                return str(val).strip()
        for v in obj.values():
            found = _deep_find_first(v, candidate_keys)
            if found:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _deep_find_first(item, candidate_keys)
            if found:
                return found
    return ""


class RebateConverter:
    """集剥壳解链与多平台高佣转链于一体的转换引擎。"""

    MOBILE_UA = (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
    )

    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ==================== 第一阶段：剥壳提取真实电商链接 ====================
    def _extract_direct_link_from_product_dict(self, product: Dict[str, Any]) -> str:
        """优先从爬虫原始字段中寻找现成的电商直达链接。"""
        candidates: List[str] = []
        redirect_data = product.get("redirect_data")
        if isinstance(redirect_data, dict):
            for k in ("link", "link_val", "url", "sub_link"):
                if redirect_data.get(k):
                    candidates.append(str(redirect_data[k]))
        for k in ("article_link", "mall_url", "clean_link", "real_url", "article_url"):
            if product.get(k):
                candidates.append(str(product[k]))

        # 先看有没有直接就是电商域名的
        for c in candidates:
            plat = detect_ecommerce_platform(c)
            if plat in {"jd", "taobao", "pdd", "vip"}:
                return c

        return candidates[0] if candidates else ""

    async def _follow_and_unwrap_redirect(self, url: str, max_hops: int = 4) -> str:
        """跟随 302 Location 或解析中转页 JS 跳转（如 go.smzdm.com / u.jd.com），还原目标电商 URL。"""
        current = (url or "").strip()
        if not current.startswith(("http://", "https://")):
            return current

        session = await self._get_session()
        headers = {
            "User-Agent": self.MOBILE_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        for _ in range(max_hops):
            # 检查 URL 查询参数里是否直接藏了目标电商链接 (如 ?url=https%3A%2F%2Fitem.jd.com...)
            parsed = urllib.parse.urlparse(current)
            qs = urllib.parse.parse_qs(parsed.query)
            for param_name in ("target", "url", "to", "tu", "3rd_url", "returnurl"):
                for val in qs.get(param_name, []):
                    decoded = urllib.parse.unquote(val)
                    if detect_ecommerce_platform(decoded) in {"jd", "taobao", "pdd", "vip"}:
                        return decoded

            try:
                async with session.get(
                    current,
                    headers=headers,
                    allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=8),
                ) as resp:
                    if resp.status in (301, 302, 303, 307, 308):
                        loc = resp.headers.get("Location", "").strip()
                        if loc:
                            next_url = urllib.parse.urljoin(current, loc)
                            current = next_url
                            plat = detect_ecommerce_platform(current)
                            # 如果已经跳到了明确的京东/淘宝详情页，即可停止
                            if _JD_SKU_RE.search(current) or _TB_ID_RE.search(current):
                                return current
                            continue

                    if resp.status == 200 and "text/html" in (resp.headers.get("Content-Type") or ""):
                        body = await resp.text(errors="ignore")
                        body = html.unescape(body[:60_000])
                        # 1. 如果是值得买文章页 (www.smzdm.com/p/...)，先找 go.smzdm.com 直达链接或直接电商链接
                        for u in _URL_RE.findall(body):
                            if detect_ecommerce_platform(u) in {"jd", "taobao", "pdd", "vip"}:
                                return u
                        go_match = _SMZDM_GO_RE.search(body)
                        if go_match and go_match.group(0) != current:
                            current = go_match.group(0)
                            continue
                        # 2. 解析 JS 变量跳转 (如 u.jd.com 的 var hrl='https://...')
                        jumped = False
                        for js_re in _JS_REDIRECT_RE:
                            m = js_re.search(body)
                            if m and m.group(1) != current:
                                current = m.group(1)
                                jumped = True
                                break
                        if jumped:
                            continue
                    break
            except Exception as exc:
                logger.debug("解链跳转换取中断 (%s): %s", current, exc)
                break

        return current

    async def _extract_from_xianbao_article(
        self,
        article_id_or_url: str,
        xianbao_base_url: str = "https://new.xianbao.fun",
    ) -> Tuple[str, List[str]]:
        """调用线报酷 /api/v1/article?id=... 提取线报正文里的全部电商链接和淘口令。"""
        raw_id = str(article_id_or_url or "").removeprefix("xb_").strip()
        m = re.search(r"(\d{4,12})", raw_id)
        if not m:
            return "", []
        aid = m.group(1)
        api_url = f"{xianbao_base_url.rstrip('/')}/api/v1/article"
        session = await self._get_session()
        try:
            async with session.get(
                api_url,
                params={"id": aid, "with_html": 1},
                headers={"User-Agent": "Mozilla/5.0 (compatible; BabyWoolMonitor/2.2)"},
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status != 200:
                    return "", []
                payload = await resp.json(content_type=None)
                data = payload.get("data") if isinstance(payload, dict) else {}
                if not isinstance(data, dict):
                    return "", []
                text_blob = " ".join(
                    str(data.get(k) or "")
                    for k in ("content", "html", "body", "yuanwen", "title", "urls")
                )
                found_targets = extract_ecommerce_targets_from_text(text_blob)
                primary = found_targets[0] if found_targets else ""
                return primary, found_targets
        except Exception as exc:
            logger.debug("读取线报酷正文链接异常 (%s): %s", aid, exc)
            return "", []

    async def extract_all_product_targets(
        self,
        product: Dict[str, Any],
        xianbao_base_url: str = "https://new.xianbao.fun",
    ) -> List[str]:
        """提取一条线报/商品里的全部真实电商链接和淘口令（支持 hxm5 线报屋、线报酷、RSS、值得买）。"""
        targets: List[str] = []

        def _append(val: str) -> None:
            v = (val or "").strip()
            if v and v not in targets:
                targets.append(v)

        # 1. 优先读取爬虫保存的 extracted_links（含 HTML <a href> 链接）
        for raw_u in product.get("extracted_links") or []:
            if detect_ecommerce_platform(str(raw_u)) in {"jd", "taobao", "pdd", "vip"}:
                _append(str(raw_u))

        # 2. 扫描正文、摘要、标题与直达字段（覆盖 hxm5 线报屋、线报酷搜索摘要、RSS 描述）
        blob_parts = [
            str(product.get("raw_content") or ""),
            str(product.get("article_summary") or ""),
            str(product.get("article_title") or ""),
        ]
        direct_field = self._extract_direct_link_from_product_dict(product)
        if detect_ecommerce_platform(direct_field) in {"jd", "taobao", "pdd", "vip"}:
            _append(direct_field)
        for t in extract_ecommerce_targets_from_text(" ".join(blob_parts)):
            _append(t)

        # 3. 若是线报酷且正文尚未含链接，调用开放详情接口 /api/v1/article 捞取正文链接
        source = str(product.get("source") or "smzdm").lower()
        if not targets and (source == "xianbao" or detect_ecommerce_platform(direct_field) == "xianbao"):
            _primary, all_xb = await self._extract_from_xianbao_article(
                product.get("article_id") or direct_field,
                xianbao_base_url=xianbao_base_url,
            )
            for t in all_xb:
                _append(t)

        # 4. 兜底返回 direct_field（例如仅 smzdm 页面需要继续解链时）
        if not targets and direct_field:
            _append(direct_field)

        return targets

    async def unwrap_product_target(
        self,
        product: Dict[str, Any],
        xianbao_base_url: str = "https://new.xianbao.fun",
    ) -> Tuple[str, str]:
        """
        输入抓取到的商品字典，返回 (首个电商原始链接或淘口令, 识别出的电商平台 jd/taobao/pdd/vip/unknown)。
        """
        targets = await self.extract_all_product_targets(product, xianbao_base_url=xianbao_base_url)
        if not targets:
            return "", "unknown"

        initial_link = targets[0]
        plat = detect_ecommerce_platform(initial_link)
        if plat in {"smzdm", "jd", "taobao"} and initial_link.startswith(("http://", "https://")):
            host = (urllib.parse.urlparse(initial_link).hostname or "").lower()
            needs_unwrap = (
                plat == "smzdm"
                or host in {"u.jd.com", "3.cn", "m.tb.cn", "e.tb.cn"}
                or (plat == "jd" and not _JD_SKU_RE.search(initial_link))
            )
            if needs_unwrap:
                unwrapped = await self._follow_and_unwrap_redirect(initial_link)
                if unwrapped and detect_ecommerce_platform(unwrapped) in {"jd", "taobao", "pdd", "vip"}:
                    initial_link = unwrapped
                    plat = detect_ecommerce_platform(initial_link)

        if plat == "jd":
            initial_link = extract_clean_jd_item_url(initial_link)

        return initial_link, plat

    # ==================== 第二阶段：四大返利引擎转链 ====================
    @staticmethod
    def compute_jd_sign(params: Dict[str, Any], app_secret: str) -> str:
        """计算京东宙斯网关 MD5 大写签名。"""
        sorted_items = sorted(
            (k, str(v)) for k, v in params.items() if v is not None and k != "sign"
        )
        body = "".join(f"{k}{v}" for k, v in sorted_items)
        raw = f"{app_secret}{body}{app_secret}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest().upper()

    async def _convert_via_jd_official(
        self,
        material_url: str,
        cfg: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """京东联盟官方开放平台直连转链（免费无中间商抽成）。"""
        app_key = (cfg.get("jd_union_app_key") or "").strip()
        app_secret = (cfg.get("jd_union_app_secret") or "").strip()
        site_id = (cfg.get("jd_union_site_id") or "").strip()
        pos_id = (cfg.get("jd_union_position_id") or "").strip()
        sub_union_id = (cfg.get("jd_union_sub_union_id") or "").strip()

        if not (app_key and app_secret and site_id):
            return None

        promo_req: Dict[str, Any] = {
            "materialId": extract_clean_jd_item_url(material_url),
            "siteId": site_id,
        }
        if pos_id.isdigit():
            promo_req["positionId"] = int(pos_id)
        if sub_union_id:
            promo_req["subUnionId"] = sub_union_id

        sys_params: Dict[str, str] = {
            "method": "jd.union.open.promotion.common.get",
            "app_key": app_key,
            "timestamp": datetime.now(_CST).strftime("%Y-%m-%d %H:%M:%S"),
            "format": "json",
            "v": "1.0",
            "sign_method": "md5",
            "360buy_param_json": json.dumps({"promotionCodeReq": promo_req}, separators=(",", ":"), ensure_ascii=False),
        }
        sys_params["sign"] = self.compute_jd_sign(sys_params, app_secret)

        session = await self._get_session()
        try:
            async with session.post("https://api.jd.com/routerjson", data=sys_params) as resp:
                outer = await resp.json(content_type=None)
                resp_node = outer.get("jd_union_open_promotion_common_get_responce") or outer.get(
                    "jd_union_open_promotion_common_get_response"
                )
                if not isinstance(resp_node, dict):
                    return None
                get_result = resp_node.get("getResult")
                inner = json.loads(get_result) if isinstance(get_result, str) else get_result
                if isinstance(inner, dict) and inner.get("code") == 200:
                    data = inner.get("data") or {}
                    click_url = data.get("clickURL") or data.get("shortURL") or ""
                    if click_url:
                        return {
                            "rebate_url": click_url,
                            "tpwd": "",
                            "commission_rate": "",
                            "commission_amount": "",
                            "provider": "京东联盟官方",
                            "platform": "jd",
                        }
                else:
                    logger.warning("京东联盟官方转链返回非200: %s", inner)
        except Exception as exc:
            logger.warning("京东联盟官方转链异常: %s", exc)
        return None

    # ==================== 淘宝联盟官方直连（TOP API） ====================
    TBK_API_URL = "https://eco.taobao.com/router/rest"

    @staticmethod
    def _tbk_sign(params: Dict[str, str], secret: str) -> str:
        """TOP 网关签名：MD5(secret + 按 key 排序的 k+v + secret) 大写。"""
        raw = secret + "".join(f"{k}{params[k]}" for k in sorted(params)) + secret
        return hashlib.md5(raw.encode("utf-8")).hexdigest().upper()

    @staticmethod
    def _tbk_ids_from_pid(cfg: Dict[str, str]) -> Tuple[str, str]:
        """从 mm_会员_站点_推广位 里推导 site_id / adzone_id。"""
        pid = (cfg.get("tb_pid") or "").strip()
        parts = pid.split("_")
        site = (cfg.get("tbk_site_id") or "").strip()
        adzone = (cfg.get("tbk_adzone_id") or "").strip()
        if len(parts) == 4 and parts[0] == "mm":
            site = site or parts[2]
            adzone = adzone or parts[3]
        return site, adzone

    async def _tbk_call(
        self,
        method: str,
        biz: Dict[str, Any],
        cfg: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        app_key = (cfg.get("tbk_app_key") or "").strip()
        app_secret = (cfg.get("tbk_app_secret") or "").strip()
        if not (app_key and app_secret):
            return None

        params: Dict[str, str] = {
            "app_key": app_key,
            "method": method,
            "format": "json",
            "v": "2.0",
            "sign_method": "md5",
            "timestamp": datetime.now(_CST).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for key, value in biz.items():
            if value is None or value == "":
                continue
            params[key] = str(value)
        params["sign"] = self._tbk_sign(params, app_secret)

        session = await self._get_session()
        try:
            async with session.post(
                self.TBK_API_URL, data=params, timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                payload = await resp.json(content_type=None)
        except Exception as exc:  # noqa: BLE001
            logger.warning("淘宝联盟接口请求异常 (%s): %s", method, exc)
            return None

        if isinstance(payload, dict) and payload.get("error_response"):
            err = payload["error_response"] or {}
            logger.warning(
                "淘宝联盟接口报错 (%s): %s / %s",
                method,
                err.get("sub_code") or err.get("code"),
                err.get("sub_msg") or err.get("msg"),
            )
        return payload if isinstance(payload, dict) else None

    async def _convert_via_tbk_official(
        self,
        target: str,
        platform: str,
        cfg: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """淘宝联盟官方万能转链 (taobao.tbk.dg.general.link.convert)：零抽成、使用官方 material_dto/item_dto 数组规范。"""
        if platform != "taobao":
            return None
        site_id, adzone_id = self._tbk_ids_from_pid(cfg)
        if not adzone_id:
            return None

        relation_id = (cfg.get("tb_relation_id") or "").strip()
        biz: Dict[str, Any] = {
            "adzone_id": adzone_id,
            "biz_scene_id": "2" if relation_id else "1",
        }
        if relation_id:
            biz["relation_id"] = relation_id

        # 优先使用 material_dto 数组（万能兼容链接、短链、淘口令）；纯数字 ID 时使用 item_dto 数组
        if re.fullmatch(r"\d{8,16}", target.strip()):
            biz["item_dto"] = json.dumps([{"item_id": target.strip()}], separators=(",", ":"), ensure_ascii=False)
        else:
            biz["material_dto"] = json.dumps([{"material_url": target.strip()}], separators=(",", ":"), ensure_ascii=False)

        payload = await self._tbk_call("taobao.tbk.dg.general.link.convert", biz, cfg)
        if not payload or payload.get("error_response"):
            # 若 material_dto 报错且能提取出商品 ID，回退尝试 item_dto
            item_id = extract_taobao_item_id(target)
            if item_id and "item_dto" not in biz:
                fallback_biz = {
                    "adzone_id": adzone_id,
                    "biz_scene_id": "1",
                    "item_dto": json.dumps([{"item_id": item_id}], separators=(",", ":"), ensure_ascii=False),
                }
                payload = await self._tbk_call("taobao.tbk.dg.general.link.convert", fallback_biz, cfg)
        if not payload or payload.get("error_response"):
            return None

        raw_url = _deep_find_first(
            payload,
            (
                "coupon_short_url",
                "cps_short_url",
                "coupon_long_url",
                "cps_long_url",
                "short_url",
                "shortUrl",
                "click_url",
                "coupon_share_url",
            ),
        )
        click_url = normalize_scheme_url(raw_url)
        tpwd = _deep_find_first(
            payload,
            (
                "coupon_short_tpwd",
                "cps_short_tpwd",
                "coupon_full_tpwd",
                "cps_full_tpwd",
                "model",
                "tpwd",
            ),
        )
        if (not click_url or not click_url.startswith("http")) and not tpwd:
            return None
        return {
            "rebate_url": click_url if click_url.startswith(("https://", "http://")) else "",
            "tpwd": tpwd or "",
            "commission_rate": _deep_find_first(payload, ("commission_rate", "income_rate")) or "",
            "commission_amount": _deep_find_first(payload, ("commission_amount", "income_info")) or "",
            "provider": "淘宝联盟官方",
            "platform": "taobao",
        }

    async def _convert_via_zhetaoke(
        self,
        target: str,
        platform: str,
        cfg: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """折淘客聚合高佣转链（淘宝/淘口令 + 京东 UnionID 免审转链）。"""
        appkey = (cfg.get("zhetaoke_appkey") or "").strip()
        if not appkey:
            return None

        session = await self._get_session()

        # 1. 京东转链
        if platform == "jd":
            union_id = (cfg.get("jd_union_id") or "").strip()
            if not union_id:
                return None
            params: Dict[str, Any] = {
                "appkey": appkey,
                "materialId": extract_clean_jd_item_url(target),
                "unionId": union_id,
                "chainType": 2,
            }
            pos_id = (cfg.get("jd_union_position_id") or "").strip()
            if pos_id:
                params["positionId"] = pos_id
            try:
                async with session.post(
                    "http://api.zhetaoke.com:20000/api/open_jing_union_open_promotion_byunionid_get.ashx",
                    data=params,
                ) as resp:
                    data = await resp.json(content_type=None)
                    short_url = _deep_find_first(data, ("shortURL", "clickURL", "shortUrl", "url"))
                    if short_url and short_url.startswith("http"):
                        return {
                            "rebate_url": short_url,
                            "tpwd": "",
                            "commission_rate": _deep_find_first(data, ("commissionShare", "commission_rate")),
                            "commission_amount": _deep_find_first(data, ("commission",)),
                            "provider": "折淘客·京东",
                            "platform": "jd",
                        }
            except Exception as exc:
                logger.warning("折淘客京东转链异常: %s", exc)
            return None

        # 2. 淘宝 / 天猫 / 淘口令转链
        if platform == "taobao":
            sid = (cfg.get("zhetaoke_sid") or "").strip()
            pid = (cfg.get("tb_pid") or "").strip()
            if not (sid and pid):
                return None
            relation_id = (cfg.get("tb_relation_id") or "").strip()

            # 若有明确商品 ID 则调 itemid 高佣接口，否则调万能口令/链接转链接口
            item_id = extract_taobao_item_id(target)
            if item_id:
                api_url = "https://api.zhetaoke.com:10001/api/open_gaoyongzhuanlian.ashx"
                params = {"appkey": appkey, "sid": sid, "pid": pid, "num_iid": item_id, "signurl": 5}
            else:
                api_url = "https://api.zhetaoke.com:10001/api/open_gaoyongzhuanlian_tkl.ashx"
                params = {"appkey": appkey, "sid": sid, "pid": pid, "tkl": target, "signurl": 5}
            if relation_id:
                params["relation_id"] = relation_id

            try:
                async with session.get(api_url, params=params) as resp:
                    data = await resp.json(content_type=None)
                    short_url = normalize_scheme_url(
                        _deep_find_first(
                            data, ("shorturl", "coupon_click_url", "short_url", "url")
                        )
                    )
                    tpwd = _deep_find_first(data, ("tkl", "tpwd", "model"))
                    if short_url or tpwd:
                        return {
                            "rebate_url": short_url if short_url.startswith(("https://", "http://")) else "",
                            "tpwd": tpwd,
                            "commission_rate": _deep_find_first(data, ("max_commission_rate", "tkrate", "commission_rate")),
                            "commission_amount": _deep_find_first(data, ("tkmoney", "commission")),
                            "provider": "折淘客·淘宝",
                            "platform": "taobao",
                        }
            except Exception as exc:
                logger.warning("折淘客淘宝转链异常: %s", exc)
            return None

        return None

    async def _convert_via_dingdanxia(
        self,
        target: str,
        platform: str,
        cfg: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """订单侠万能高佣转链（淘宝 + 京东 + 拼多多）。"""
        apikey = (cfg.get("dingdanxia_apikey") or "").strip()
        if not apikey:
            return None

        session = await self._get_session()

        if platform == "taobao":
            payload: Dict[str, Any] = {
                "apikey": apikey,
                "content": target,
                "extspk": "true",
                "tpwd": "true",
            }
            if (cfg.get("tb_pid") or "").strip():
                payload["pid"] = cfg["tb_pid"].strip()
            if (cfg.get("tb_relation_id") or "").strip():
                payload["relation_id"] = cfg["tb_relation_id"].strip()
            try:
                async with session.post("http://api.tbk.dingdanxia.com/tbk/wn_convert", data=payload) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("code") == 200:
                        d = res.get("data") or {}
                        rebate_url = normalize_scheme_url(
                            d.get("short_url") or d.get("coupon_click_url") or d.get("item_url") or ""
                        )
                        tpwd = d.get("tpwd") or d.get("long_tpwd") or ""
                        if rebate_url or tpwd:
                            return {
                                "rebate_url": rebate_url if rebate_url.startswith(("https://", "http://")) else "",
                                "tpwd": tpwd,
                                "commission_rate": str(d.get("max_commission_rate") or ""),
                                "commission_amount": str(d.get("commission") or ""),
                                "provider": "订单侠·淘宝",
                                "platform": "taobao",
                            }
            except Exception as exc:
                logger.warning("订单侠淘宝转链异常: %s", exc)
            return None

        if platform == "jd":
            payload = {
                "apikey": apikey,
                "materialId": extract_clean_jd_item_url(target),
                "autoSearch": "true",
            }
            if (cfg.get("jd_union_id") or "").strip():
                payload["unionId"] = cfg["jd_union_id"].strip()
            if (cfg.get("jd_union_position_id") or "").strip():
                payload["positionId"] = cfg["jd_union_position_id"].strip()
            try:
                async with session.post("http://api.tbk.dingdanxia.com/jd/by_unionid_promotion", data=payload) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("code") == 200:
                        d = res.get("data") or {}
                        rebate_url = d.get("shortURL") or d.get("clickURL") or ""
                        if rebate_url:
                            return {
                                "rebate_url": rebate_url,
                                "tpwd": "",
                                "commission_rate": str(d.get("commissionShare") or ""),
                                "commission_amount": "",
                                "provider": "订单侠·京东",
                                "platform": "jd",
                            }
            except Exception as exc:
                logger.warning("订单侠京东转链异常: %s", exc)
            return None

        if platform == "pdd":
            pdd_pid = (cfg.get("pdd_pid") or "").strip()
            if not pdd_pid:
                return None
            payload = {
                "apikey": apikey,
                "source_url": target,
                "pid": pdd_pid,
            }
            try:
                async with session.post("http://api.tbk.dingdanxia.com/pdd/url_convert", data=payload) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("code") == 200:
                        d = res.get("data") or {}
                        rebate_url = d.get("short_url") or d.get("mobile_short_url") or d.get("url") or ""
                        if rebate_url:
                            return {
                                "rebate_url": rebate_url,
                                "tpwd": "",
                                "commission_rate": "",
                                "commission_amount": "",
                                "provider": "订单侠·拼多多",
                                "platform": "pdd",
                            }
            except Exception as exc:
                logger.warning("订单侠拼多多转链异常: %s", exc)
            return None

        return None

    async def _convert_via_custom_api(
        self,
        target: str,
        platform: str,
        cfg: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """自定义万能转链 API（对接用户自己的返利机器人、好单库、维易或自建服务）。"""
        api_url = (cfg.get("custom_rebate_api_url") or "").strip()
        if not api_url.startswith(("http://", "https://")):
            return None

        token = (cfg.get("custom_rebate_api_token") or "").strip()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        body_tpl = (cfg.get("custom_rebate_body_template") or "").strip()
        if body_tpl:
            rendered = (
                body_tpl.replace("{url}", target)
                .replace("{text}", target)
                .replace("{platform}", platform)
                .replace("{token}", token)
            )
            try:
                payload = json.loads(rendered)
            except json.JSONDecodeError:
                payload = {"url": target, "content": target, "platform": platform}
        else:
            payload = {"url": target, "content": target, "platform": platform}

        session = await self._get_session()
        try:
            async with session.post(api_url, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                rebate_url = normalize_scheme_url(
                    _deep_find_first(
                        data,
                        ("rebate_url", "short_url", "shortURL", "click_url", "clickURL", "coupon_click_url", "url"),
                    )
                )
                tpwd = _deep_find_first(data, ("tpwd", "tkl", "tao_pwd"))
                if rebate_url or tpwd:
                    return {
                        "rebate_url": rebate_url if rebate_url.startswith(("https://", "http://")) else "",
                        "tpwd": tpwd,
                        "commission_rate": _deep_find_first(data, ("commission_rate", "commissionShare", "rate")),
                        "commission_amount": _deep_find_first(data, ("commission", "commission_amount", "rebate")),
                        "provider": "自定义转链接口",
                        "platform": platform,
                    }
        except Exception as exc:
            logger.warning("自定义返利接口请求异常: %s", exc)
        return None

    async def convert_target(
        self,
        raw_target: str,
        cfg: Dict[str, str],
        xianbao_base_url: str = "https://new.xianbao.fun",
    ) -> Dict[str, Any]:
        """
        对单条任意链接或淘口令执行「剥壳 + 高佣转链」（供手动洗链工具和自动化通知共用）。
        """
        text = (raw_target or "").strip()
        if not text:
            return {"converted": False, "original_url": "", "final_url": "", "message": "输入内容为空"}

        # 如果传入的是整段线报文案，先从中提取第一个真实电商链接或淘口令
        extracted_inline = extract_ecommerce_targets_from_text(text)
        unwrapped = extracted_inline[0] if extracted_inline else text
        plat = detect_ecommerce_platform(unwrapped)

        # 如果传入的是值得买、线报酷或线报屋链接，先剥壳
        if plat == "xianbao":
            primary, _ = await self._extract_from_xianbao_article(unwrapped, xianbao_base_url=xianbao_base_url)
            if primary:
                unwrapped = primary
                plat = detect_ecommerce_platform(unwrapped)

        if plat in {"smzdm", "hxm5", "xianbao", "jd", "taobao"} and unwrapped.startswith(("http://", "https://")):
            host = (urllib.parse.urlparse(unwrapped).hostname or "").lower()
            if (
                plat in {"smzdm", "hxm5", "xianbao"}
                or host in {"u.jd.com", "3.cn"}
                or (plat == "jd" and not _JD_SKU_RE.search(unwrapped))
            ):
                followed = await self._follow_and_unwrap_redirect(unwrapped)
                if followed and detect_ecommerce_platform(followed) in {"jd", "taobao", "pdd", "vip"}:
                    unwrapped = followed
                    plat = detect_ecommerce_platform(unwrapped)

        if plat == "jd":
            unwrapped = extract_clean_jd_item_url(unwrapped)

        if plat not in {"jd", "taobao", "pdd", "vip"}:
            return {
                "converted": False,
                "platform": plat,
                "original_url": text,
                "unwrapped_url": unwrapped,
                "final_url": unwrapped or text,
                "tpwd": "",
                "message": "未能从该链接中提取出京东/淘宝/拼多多商品链接，已保留原链接",
            }

        # 按优先级尝试已配置的转链通道：
        # 京东：优先官方联盟直连 -> 订单侠 -> 折淘客 -> 自定义接口
        # 淘宝/拼多多：订单侠 -> 折淘客 -> 自定义接口
        result: Optional[Dict[str, Any]] = None
        if plat == "jd":
            result = (
                await self._convert_via_jd_official(unwrapped, cfg)
                or await self._convert_via_dingdanxia(unwrapped, plat, cfg)
                or await self._convert_via_zhetaoke(unwrapped, plat, cfg)
                or await self._convert_via_custom_api(unwrapped, plat, cfg)
            )
        else:
            result = None
            if plat == "taobao":
                result = await self._convert_via_tbk_official(unwrapped, plat, cfg)
            result = result or (
                await self._convert_via_dingdanxia(unwrapped, plat, cfg)
                or await self._convert_via_zhetaoke(unwrapped, plat, cfg)
                or await self._convert_via_custom_api(unwrapped, plat, cfg)
            )

        result = result or {}
        final_rebate_url = normalize_scheme_url(str(result.get("rebate_url") or ""))
        if final_rebate_url == unwrapped or not final_rebate_url.startswith(("http://", "https://")):
            final_rebate_url = ""
        if final_rebate_url or result.get("tpwd"):
            return {
                "converted": True,
                "platform": plat,
                "provider": result.get("provider", ""),
                "original_url": text,
                "unwrapped_url": unwrapped,
                "final_url": final_rebate_url,
                "rebate_url": final_rebate_url,
                "tpwd": result.get("tpwd", ""),
                "commission_rate": result.get("commission_rate", ""),
                "commission_amount": result.get("commission_amount", ""),
                "message": "已生成推广链接" if final_rebate_url else "已生成推广口令，请复制到淘宝使用",
            }

        return {
            "converted": False,
            "platform": plat,
            "original_url": text,
            "unwrapped_url": unwrapped,
            "final_url": unwrapped,
            "tpwd": "",
            "message": f"已剥离原推广尾巴还原为纯净 {plat.upper()} 链接，但当前未配置对应平台的返利转链密钥",
        }

    async def enrich_product_with_rebate(
        self,
        product: Dict[str, Any],
        cfg: Dict[str, str],
        force_convert: bool = False,
    ) -> Dict[str, Any]:
        """
        在推送新品前处理链接：
        1. 什么值得买 (smzdm)：默认遵守 rebate_skip_smzdm=true 不转链，直接保留值得买原链接方便看凑单攻略。
        2. 线报源 (hxm5 线报屋 / xianbao 线报酷 / rss)：
           - 自动剥壳提取正文里的全部真实电商链接（支持多链接如券链+商品链）
           - 开启 rebate_enabled 时自动转为你的专属返利链接 + 淘口令
           - 即使无佣金或未配返利密钥，也把剥出的真实直达链接放到推送主按钮（原线报页放次按钮），无需再进线报网二次点击！
        """
        source = str(product.get("source") or "smzdm").lower()
        skip_smzdm = _as_bool(cfg.get("rebate_skip_smzdm"), True)
        rebate_on = force_convert or _as_bool(cfg.get("rebate_enabled"), False)

        # 值得买源：若开启“跳过值得买”且非手动强制转链，直接保持原样
        if source == "smzdm" and skip_smzdm and not force_convert:
            return product

        # 若既不是线报源又没开返利，无需处理
        is_xianbao_source = source in {"hxm5", "xianbao", "rss"}
        if not is_xianbao_source and not rebate_on:
            return product

        original_source_url = str(product.get("source_article_url") or product.get("article_url") or "")
        xianbao_base = cfg.get("xianbao_base_url") or "https://new.xianbao.fun"
        raw_targets = await self.extract_all_product_targets(product, xianbao_base_url=xianbao_base)
        if not raw_targets:
            return product

        direct_links: List[Dict[str, Any]] = []
        best_converted: Optional[Dict[str, Any]] = None
        first_direct_http: Optional[Dict[str, Any]] = None

        # 最多处理前 4 个电商目标（覆盖 领券链 + 凑单链 + 主商品链）
        for raw_t in raw_targets[:4]:
            plat = detect_ecommerce_platform(raw_t)
            if plat not in {"jd", "taobao", "pdd", "vip", "smzdm", "hxm5", "xianbao"}:
                continue

            if rebate_on:
                conv = await self.convert_target(raw_t, cfg, xianbao_base_url=xianbao_base)
            else:
                # 仅剥壳直达，不调用返利 API
                unwrapped = raw_t
                if plat == "xianbao":
                    primary_xb, _ = await self._extract_from_xianbao_article(raw_t, xianbao_base_url=xianbao_base)
                    if primary_xb:
                        unwrapped = primary_xb
                        plat = detect_ecommerce_platform(unwrapped)
                if unwrapped.startswith(("http://", "https://")):
                    host = (urllib.parse.urlparse(unwrapped).hostname or "").lower()
                    if (
                        plat in {"smzdm", "hxm5", "xianbao"}
                        or host in {"u.jd.com", "3.cn", "m.tb.cn", "e.tb.cn"}
                        or (plat == "jd" and not _JD_SKU_RE.search(unwrapped))
                    ):
                        followed = await self._follow_and_unwrap_redirect(unwrapped)
                        if followed and detect_ecommerce_platform(followed) in {"jd", "taobao", "pdd", "vip"}:
                            unwrapped = followed
                            plat = detect_ecommerce_platform(unwrapped)
                if plat == "jd":
                    unwrapped = extract_clean_jd_item_url(unwrapped)
                conv = {
                    "converted": False,
                    "platform": plat,
                    "provider": "",
                    "final_url": unwrapped,
                    "tpwd": unwrapped if _TPWD_RE.fullmatch(unwrapped) else "",
                    "commission_rate": "",
                    "commission_amount": "",
                }

            # 如果剥壳后仍然是原线报壳域名（未能剥出真实电商链且未转链），则不当作直达链覆盖原链接
            final_url = normalize_scheme_url(str(conv.get("final_url") or ""))
            rebate_url = final_url if conv.get("converted") else ""
            if not final_url and conv.get("tpwd"):
                final_url = str(conv.get("unwrapped_url") or "")
            final_plat = detect_ecommerce_platform(final_url) if final_url else str(conv.get("platform") or plat)
            if not conv.get("converted") and final_plat in {"hxm5", "xianbao", "unknown"} and not conv.get("tpwd"):
                continue
            tpwd = str(conv.get("tpwd") or "")
            entry = {
                "url": final_url if final_url.startswith(("http://", "https://")) else "",
                "tpwd": tpwd,
                "rebate_url": rebate_url,
                "converted": bool(conv.get("converted")),
                "provider": str(conv.get("provider") or ""),
                "platform": str(conv.get("platform") or plat),
                "commission_rate": str(conv.get("commission_rate") or ""),
                "commission_amount": str(conv.get("commission_amount") or ""),
            }
            if entry["url"] or entry["tpwd"]:
                direct_links.append(entry)
                if entry["converted"] and (best_converted is None or (rebate_url and not best_converted["rebate_url"])):
                    best_converted = entry
                if entry["url"] and first_direct_http is None:
                    first_direct_http = entry

        chosen = best_converted or first_direct_http
        if not chosen and direct_links:
            chosen = direct_links[0]
        if not chosen:
            return product

        product["source_article_url"] = original_source_url
        product["direct_links"] = direct_links
        if chosen.get("url"):
            product["article_url"] = chosen["url"]
            product["direct_unwrapped"] = True
        product["rebate_url"] = chosen["rebate_url"]
        product["rebate_converted"] = bool(chosen.get("converted"))
        product["rebate_provider"] = chosen.get("provider", "")
        product["rebate_tpwd"] = chosen.get("tpwd", "")
        product["rebate_rate"] = chosen.get("commission_rate", "")
        product["rebate_amount"] = chosen.get("commission_amount", "")
        return product

    # ==================== 第三阶段：返利配置格式校验 + 在线接口体检 ====================
    DEFAULT_TEST_JD_URL = "https://item.jd.com/100012043978.html"
    DEFAULT_TEST_TB_ITEM_ID = "520813250866"

    @staticmethod
    def validate_config_format(cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
        """静态检查返利推广位格式、组合必填依赖与自定义 JSON 模板合法性。"""
        checks: List[Dict[str, Any]] = []
        val = lambda k: str(cfg.get(k) or "").strip()

        tb_pid = val("tb_pid")
        jd_union_id = val("jd_union_id")
        jd_pos_id = val("jd_union_position_id")
        pdd_pid = val("pdd_pid")

        ztk_key = val("zhetaoke_appkey")
        ztk_sid = val("zhetaoke_sid")
        ddx_key = val("dingdanxia_apikey")

        jd_app_key = val("jd_union_app_key")
        jd_app_secret = val("jd_union_app_secret")
        jd_site_id = val("jd_union_site_id")

        tbk_app_key = val("tbk_app_key")
        tbk_app_secret = val("tbk_app_secret")

        custom_url = val("custom_rebate_api_url")
        custom_tpl = val("custom_rebate_body_template")

        # 1. 淘宝 PID 格式校验
        if tb_pid:
            if re.fullmatch(r"mm_\d+_\d+_\d+", tb_pid):
                checks.append({
                    "id": "format_tb_pid",
                    "name": "淘宝联盟 PID 格式",
                    "category": "format",
                    "status": "ok",
                    "message": f"三段式 PID 格式正确 ({tb_pid[:16]}...)",
                })
            else:
                checks.append({
                    "id": "format_tb_pid",
                    "name": "淘宝联盟 PID 格式",
                    "category": "format",
                    "status": "error",
                    "message": "格式有误！淘宝 PID 应为三段式 mm_数字_数字_数字（例如 mm_123456_7890_1111），请勿只填最后一段推广位 ID 或包含空格。",
                })

        # 2. 京东数字 UnionID 格式校验
        if jd_union_id:
            if re.fullmatch(r"\d{5,20}", jd_union_id):
                checks.append({
                    "id": "format_jd_union_id",
                    "name": "京东联盟数字 UnionID",
                    "category": "format",
                    "status": "ok",
                    "message": f"纯数字格式正确 ({jd_union_id})",
                })
            else:
                checks.append({
                    "id": "format_jd_union_id",
                    "name": "京东联盟数字 UnionID",
                    "category": "format",
                    "status": "error",
                    "message": "格式有误！京东 UnionID 应为纯数字（在京粉 App「我的」或 union.jd.com 个人中心查看），不能含字母或空格。",
                })

        # 3. 京东推广位 ID 格式校验
        if jd_pos_id and not re.fullmatch(r"\d+", jd_pos_id):
            checks.append({
                "id": "format_jd_pos_id",
                "name": "京东子推广位 positionId",
                "category": "format",
                "status": "error",
                "message": "格式有误！positionId 必须是纯数字，若不确定请直接留空。",
            })

        # 4. 拼多多 PID 格式校验
        if pdd_pid:
            if re.fullmatch(r"\d+_\d+", pdd_pid):
                checks.append({
                    "id": "format_pdd_pid",
                    "name": "拼多多推广位 PID",
                    "category": "format",
                    "status": "ok",
                    "message": f"格式正确 ({pdd_pid})",
                })
            else:
                checks.append({
                    "id": "format_pdd_pid",
                    "name": "拼多多推广位 PID",
                    "category": "format",
                    "status": "error",
                    "message": "格式有误！拼多多推广位 PID 通常为「数字_数字」（例如 8735184_70977074）。",
                })

        # 5. 折淘客组合完整度检查
        if ztk_key:
            if tb_pid and not ztk_sid:
                checks.append({
                    "id": "combo_zhetaoke_tb",
                    "name": "折淘客 · 淘宝依赖项",
                    "category": "format",
                    "status": "warning",
                    "message": "已填折淘客 AppKey 和淘宝 PID，但缺少「折淘客淘宝授权 SID」——淘宝链接将无法走折淘客转链（京东不受影响）。",
                })
            elif ztk_sid and not tb_pid:
                checks.append({
                    "id": "combo_zhetaoke_tb",
                    "name": "折淘客 · 淘宝依赖项",
                    "category": "format",
                    "status": "error",
                    "message": "已填折淘客 SID，但未填「淘宝联盟三段式 PID」，无法生成淘宝返利链接。",
                })
            if not jd_union_id and not (ztk_sid and tb_pid):
                checks.append({
                    "id": "combo_zhetaoke_any",
                    "name": "折淘客配置完整度",
                    "category": "format",
                    "status": "error",
                    "message": "只填了折淘客 AppKey，请至少再填「京东 UnionID」或「淘宝 SID + 淘宝 PID」之一。",
                })
        elif ztk_sid:
            checks.append({
                "id": "combo_zhetaoke_key",
                "name": "折淘客 AppKey 缺失",
                "category": "format",
                "status": "error",
                "message": "填了折淘客 SID，但忘记填写「折淘客 AppKey」。",
            })

        # 6. 京东官方直连三件套完整度检查
        jd_official_fields = [jd_app_key, jd_app_secret, jd_site_id]
        if any(jd_official_fields) and not all(jd_official_fields):
            missing = []
            if not jd_app_key:
                missing.append("AppKey")
            if not jd_app_secret:
                missing.append("AppSecret")
            if not jd_site_id:
                missing.append("备案网站/APP ID (siteId)")
            checks.append({
                "id": "combo_jd_official",
                "name": "京东联盟官方直连完整度",
                "category": "format",
                "status": "error",
                "message": f"配置不完整，还缺少：{'、'.join(missing)}。",
            })

        # 6.1 淘宝联盟官方直连格式校验
        if tbk_app_key or tbk_app_secret:
            if not (tbk_app_key and tbk_app_secret):
                checks.append({
                    "id": "combo_tbk_official",
                    "name": "淘宝联盟官方直连完整度",
                    "category": "format",
                    "status": "error",
                    "message": "AppKey 和 AppSecret 必须成对填写（淘宝开放平台 → 应用 → 查看密钥）。",
                })
            else:
                checks.append({
                    "id": "format_tbk_official",
                    "name": "淘宝联盟官方直连",
                    "category": "format",
                    "status": "ok",
                    "message": f"已配置 AppKey ({tbk_app_key[:6]}...)，推广位将从 PID 推导。",
                })
            if not tb_pid:
                checks.append({
                    "id": "combo_tbk_pid",
                    "name": "淘宝联盟官方 · 推广位",
                    "category": "format",
                    "status": "error",
                    "message": "缺少淘宝 PID，无法推导站点 ID 与推广位 ID，官方转链会用不了。",
                })

        # 7. 自定义转链接口格式校验
        if custom_url:
            if not custom_url.startswith(("http://", "https://")):
                checks.append({
                    "id": "format_custom_url",
                    "name": "自定义转链接口 URL",
                    "category": "format",
                    "status": "error",
                    "message": "URL 必须以 http:// 或 https:// 开头。",
                })
            if custom_tpl:
                sample = (
                    custom_tpl.replace("{url}", "https://item.jd.com/100012043978.html")
                    .replace("{text}", "test")
                    .replace("{platform}", "jd")
                    .replace("{token}", "tok")
                )
                try:
                    json.loads(sample)
                    checks.append({
                        "id": "format_custom_tpl",
                        "name": "自定义 JSON 请求体模板",
                        "category": "format",
                        "status": "ok",
                        "message": "JSON 模板语法校验通过。",
                    })
                except json.JSONDecodeError as exc:
                    checks.append({
                        "id": "format_custom_tpl",
                        "name": "自定义 JSON 请求体模板",
                        "category": "format",
                        "status": "error",
                        "message": f"JSON 语法有误，请检查双引号与逗号：{exc}",
                    })

        # 8. 没有任何通道配置时的提示
        has_any_provider = bool(
            ztk_key
            or ddx_key
            or all(jd_official_fields)
            or (tbk_app_key and tbk_app_secret)
            or custom_url
        )
        if not has_any_provider:
            checks.append({
                "id": "no_provider",
                "name": "返利转链通道",
                "category": "format",
                "status": "error",
                "message": "尚未填写任何转链平台密钥（折淘客 / 订单侠 / 淘宝联盟官方 / 京东联盟官方 / 自定义接口至少配一个才能转链）。",
            })
        elif not _as_bool(cfg.get("rebate_enabled"), False):
            checks.append({
                "id": "master_switch_off",
                "name": "自动转链总开关",
                "category": "format",
                "status": "warning",
                "message": "顶部「开启抓取新品自动走我的返利」总开关目前为关闭状态，测试通过后记得打开并点击保存！",
            })

        return checks

    async def _probe_jd_official(self, cfg: Dict[str, str], test_jd_url: str) -> Dict[str, Any]:
        app_key = (cfg.get("jd_union_app_key") or "").strip()
        app_secret = (cfg.get("jd_union_app_secret") or "").strip()
        site_id = (cfg.get("jd_union_site_id") or "").strip()
        pos_id = (cfg.get("jd_union_position_id") or "").strip()
        sub_union_id = (cfg.get("jd_union_sub_union_id") or "").strip()

        promo_req: Dict[str, Any] = {
            "materialId": extract_clean_jd_item_url(test_jd_url),
            "siteId": site_id,
        }
        if pos_id.isdigit():
            promo_req["positionId"] = int(pos_id)
        if sub_union_id:
            promo_req["subUnionId"] = sub_union_id

        sys_params: Dict[str, str] = {
            "method": "jd.union.open.promotion.common.get",
            "app_key": app_key,
            "timestamp": datetime.now(_CST).strftime("%Y-%m-%d %H:%M:%S"),
            "format": "json",
            "v": "1.0",
            "sign_method": "md5",
            "360buy_param_json": json.dumps({"promotionCodeReq": promo_req}, separators=(",", ":"), ensure_ascii=False),
        }
        sys_params["sign"] = self.compute_jd_sign(sys_params, app_secret)

        session = await self._get_session()
        try:
            async with session.post(
                "https://api.jd.com/routerjson",
                data=sys_params,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                outer = await resp.json(content_type=None)
                if not isinstance(outer, dict):
                    return {"id": "live_jd_official", "name": "京东联盟官方直连实测", "category": "live", "status": "error", "message": f"网关返回异常 (HTTP {resp.status})"}
                if "error_response" in outer:
                    err = outer["error_response"]
                    zh = err.get("zh_desc") or err.get("en_desc") or str(err)
                    return {"id": "live_jd_official", "name": "京东联盟官方直连实测", "category": "live", "status": "error", "message": f"京东网关拒签：{zh}（请核对 AppKey / AppSecret / 接口权限）"}
                resp_node = outer.get("jd_union_open_promotion_common_get_responce") or outer.get("jd_union_open_promotion_common_get_response") or {}
                get_result = resp_node.get("getResult")
                inner = json.loads(get_result) if isinstance(get_result, str) else (get_result or {})
                if isinstance(inner, dict) and inner.get("code") == 200:
                    click_url = (inner.get("data") or {}).get("clickURL") or (inner.get("data") or {}).get("shortURL") or ""
                    if click_url:
                        return {
                            "id": "live_jd_official",
                            "name": "京东联盟官方直连实测",
                            "category": "live",
                            "status": "ok",
                            "message": "鉴权与实时转链通过！已成功生成官方京粉推广链接。",
                            "sample_url": click_url,
                        }
                msg = inner.get("message") if isinstance(inner, dict) else str(outer)[:140]
                return {"id": "live_jd_official", "name": "京东联盟官方直连实测", "category": "live", "status": "error", "message": f"京东接口返回失败：{msg}"}
        except Exception as exc:
            return {"id": "live_jd_official", "name": "京东联盟官方直连实测", "category": "live", "status": "error", "message": f"网络请求失败：{exc}"}

    async def _probe_tbk_official(self, cfg: Dict[str, str], test_tb_target: str) -> Dict[str, Any]:
        """在线实测淘宝联盟官方直连 (taobao.tbk.dg.general.link.convert)。"""
        _site_id, adzone_id = self._tbk_ids_from_pid(cfg)
        if not adzone_id:
            return {
                "id": "live_tbk_official",
                "name": "淘宝联盟官方直连实测",
                "category": "live",
                "status": "error",
                "message": "未能从淘宝 PID 中推导出推广位 adzone_id，请检查三段式 mm_xxx_xxx_xxx 格式。",
            }

        target = (test_tb_target or "").strip() or self.DEFAULT_TEST_TB_ITEM_ID
        relation_id = (cfg.get("tb_relation_id") or "").strip()
        biz: Dict[str, Any] = {
            "adzone_id": adzone_id,
            "biz_scene_id": "2" if relation_id else "1",
        }
        if relation_id:
            biz["relation_id"] = relation_id
        if re.fullmatch(r"\d{8,16}", target):
            biz["item_dto"] = json.dumps([{"item_id": target}], separators=(",", ":"), ensure_ascii=False)
        else:
            biz["material_dto"] = json.dumps([{"material_url": target}], separators=(",", ":"), ensure_ascii=False)

        payload = await self._tbk_call("taobao.tbk.dg.general.link.convert", biz, cfg)
        if not payload:
            return {
                "id": "live_tbk_official",
                "name": "淘宝联盟官方直连实测",
                "category": "live",
                "status": "error",
                "message": "请求淘宝开放平台网关失败，请检查容器网络是否可访问 eco.taobao.com。",
            }

        if payload.get("error_response"):
            err = payload["error_response"] or {}
            code = err.get("sub_code") or err.get("code") or ""
            msg = err.get("sub_msg") or err.get("msg") or str(err)[:160]
            if any(k in str(msg) for k in ("下架", "未加入", "无佣金", "不存在", "无推广", "item not found")):
                return {
                    "id": "live_tbk_official",
                    "name": "淘宝联盟官方直连实测",
                    "category": "live",
                    "status": "warning",
                    "message": f"AppKey/AppSecret 鉴权已通过，但测试商品暂不可推广 ({code}: {msg})，请粘贴在售淘宝链接复测。",
                }
            return {
                "id": "live_tbk_official",
                "name": "淘宝联盟官方直连实测",
                "category": "live",
                "status": "error",
                "message": f"淘宝官方接口报错 ({code}): {msg}",
            }

        raw_url = _deep_find_first(
            payload,
            (
                "coupon_short_url",
                "cps_short_url",
                "coupon_long_url",
                "cps_long_url",
                "short_url",
                "shortUrl",
                "click_url",
                "coupon_share_url",
            ),
        )
        click_url = normalize_scheme_url(raw_url)
        tpwd = _deep_find_first(
            payload,
            (
                "coupon_short_tpwd",
                "cps_short_tpwd",
                "coupon_full_tpwd",
                "cps_full_tpwd",
                "model",
                "tpwd",
            ),
        )
        if click_url.startswith("http") or tpwd:
            return {
                "id": "live_tbk_official",
                "name": "淘宝联盟官方直连实测",
                "category": "live",
                "status": "ok",
                "message": f"淘宝联盟官方万能转链通过！{f'已生成淘口令 {tpwd}' if tpwd else '已生成官方返利链接'}",
                "sample_url": click_url if click_url.startswith("http") else "",
            }

        detail_msg = _deep_find_first(payload, ("msg", "message", "sub_msg")) or str(payload)[:160]
        return {
            "id": "live_tbk_official",
            "name": "淘宝联盟官方直连实测",
            "category": "live",
            "status": "warning",
            "message": f"接口已连通但未返回转链结果（测试商品可能无推广计划）：{detail_msg}",
        }

    async def _probe_zhetaoke_jd(self, cfg: Dict[str, str], test_jd_url: str) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "appkey": (cfg.get("zhetaoke_appkey") or "").strip(),
            "materialId": extract_clean_jd_item_url(test_jd_url),
            "unionId": (cfg.get("jd_union_id") or "").strip(),
            "chainType": 2,
        }
        pos_id = (cfg.get("jd_union_position_id") or "").strip()
        if pos_id:
            params["positionId"] = pos_id

        session = await self._get_session()
        try:
            async with session.post(
                "http://api.zhetaoke.com:20000/api/open_jing_union_open_promotion_byunionid_get.ashx",
                data=params,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                data = await resp.json(content_type=None)
                short_url = _deep_find_first(data, ("shortURL", "clickURL", "shortUrl", "url"))
                if short_url and short_url.startswith("http"):
                    return {
                        "id": "live_zhetaoke_jd",
                        "name": "折淘客 · 京东在线实测",
                        "category": "live",
                        "status": "ok",
                        "message": "密钥与 UnionID 校验通过！已成功生成京粉返利短链。",
                        "sample_url": short_url,
                    }
                err_msg = _deep_find_first(data, ("message", "msg", "content", "error_msg")) or str(data)[:140]
                return {"id": "live_zhetaoke_jd", "name": "折淘客 · 京东在线实测", "category": "live", "status": "error", "message": f"折淘客返回失败：{err_msg}"}
        except Exception as exc:
            return {"id": "live_zhetaoke_jd", "name": "折淘客 · 京东在线实测", "category": "live", "status": "error", "message": f"请求折淘客失败：{exc}"}

    async def _probe_zhetaoke_tb(self, cfg: Dict[str, str], test_tb_target: str) -> Dict[str, Any]:
        appkey = (cfg.get("zhetaoke_appkey") or "").strip()
        sid = (cfg.get("zhetaoke_sid") or "").strip()
        pid = (cfg.get("tb_pid") or "").strip()
        item_id = extract_taobao_item_id(test_tb_target) or (
            test_tb_target if re.fullmatch(r"\d{8,16}", test_tb_target) else self.DEFAULT_TEST_TB_ITEM_ID
        )
        params: Dict[str, Any] = {
            "appkey": appkey,
            "sid": sid,
            "pid": pid,
            "num_iid": item_id,
            "signurl": 5,
        }
        if (cfg.get("tb_relation_id") or "").strip():
            params["relation_id"] = cfg["tb_relation_id"].strip()

        session = await self._get_session()
        try:
            async with session.get(
                "https://api.zhetaoke.com:10001/api/open_gaoyongzhuanlian.ashx",
                params=params,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                data = await resp.json(content_type=None)
                short_url = _deep_find_first(data, ("shorturl", "coupon_click_url", "item_url", "short_url"))
                tpwd = _deep_find_first(data, ("tkl", "tpwd"))
                if short_url or tpwd:
                    return {
                        "id": "live_zhetaoke_tb",
                        "name": "折淘客 · 淘宝在线实测",
                        "category": "live",
                        "status": "ok",
                        "message": f"AppKey / SID / PID 全部通过！{f'已生成淘口令 {tpwd}' if tpwd else '已生成高佣链接'}",
                        "sample_url": short_url,
                    }
                err_msg = _deep_find_first(data, ("msg", "message", "sub_msg", "content")) or str(data)[:160]
                # 区分“示例商品下架/无计划（鉴权其实通过）”与“AppKey/SID/PID 无效”
                if any(k in err_msg for k in ("下架", "未加入", "不存在商品", "无佣金", "item not found")):
                    return {
                        "id": "live_zhetaoke_tb",
                        "name": "折淘客 · 淘宝在线实测",
                        "category": "live",
                        "status": "warning",
                        "message": f"接口鉴权已连通，但默认测试商品暂不可推广（{err_msg}），建议在「在线手动洗链」贴一个当前在售淘宝链接复测。",
                    }
                return {"id": "live_zhetaoke_tb", "name": "折淘客 · 淘宝在线实测", "category": "live", "status": "error", "message": f"折淘客淘宝校验失败：{err_msg}"}
        except Exception as exc:
            return {"id": "live_zhetaoke_tb", "name": "折淘客 · 淘宝在线实测", "category": "live", "status": "error", "message": f"请求折淘客失败：{exc}"}

    async def _probe_dingdanxia(self, cfg: Dict[str, str], test_jd_url: str, test_tb_target: str) -> List[Dict[str, Any]]:
        apikey = (cfg.get("dingdanxia_apikey") or "").strip()
        session = await self._get_session()
        results: List[Dict[str, Any]] = []

        # 实测订单侠淘宝（若填了 tb_pid 或未填任何特定 ID 时默认测试淘宝接口鉴权）
        tb_pid = (cfg.get("tb_pid") or "").strip()
        jd_uid = (cfg.get("jd_union_id") or "").strip()
        if tb_pid or not jd_uid:
            payload: Dict[str, Any] = {
                "apikey": apikey,
                "content": test_tb_target or self.DEFAULT_TEST_TB_ITEM_ID,
                "tpwd": "true",
            }
            if tb_pid:
                payload["pid"] = tb_pid
            try:
                async with session.post(
                    "http://api.tbk.dingdanxia.com/tbk/wn_convert",
                    data=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("code") == 200:
                        d = res.get("data") or {}
                        u = d.get("short_url") or d.get("coupon_click_url") or ""
                        results.append({
                            "id": "live_ddx_tb",
                            "name": "订单侠 · 淘宝万能转链实测",
                            "category": "live",
                            "status": "ok",
                            "message": "订单侠 ApiKey 与淘宝授权校验通过！",
                            "sample_url": u,
                        })
                    else:
                        msg = (res.get("msg") if isinstance(res, dict) else str(res)) or "未知错误"
                        status = "warning" if any(k in msg for k in ("下架", "未加入", "无推广")) else "error"
                        results.append({
                            "id": "live_ddx_tb",
                            "name": "订单侠 · 淘宝万能转链实测",
                            "category": "live",
                            "status": status,
                            "message": f"订单侠返回：{msg}",
                        })
            except Exception as exc:
                results.append({"id": "live_ddx_tb", "name": "订单侠 · 淘宝万能转链实测", "category": "live", "status": "error", "message": f"网络请求失败：{exc}"})

        if jd_uid:
            payload = {
                "apikey": apikey,
                "materialId": extract_clean_jd_item_url(test_jd_url),
                "unionId": jd_uid,
                "autoSearch": "true",
            }
            try:
                async with session.post(
                    "http://api.tbk.dingdanxia.com/jd/by_unionid_promotion",
                    data=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    res = await resp.json(content_type=None)
                    if isinstance(res, dict) and res.get("code") == 200:
                        d = res.get("data") or {}
                        u = d.get("shortURL") or d.get("clickURL") or ""
                        results.append({
                            "id": "live_ddx_jd",
                            "name": "订单侠 · 京东转链实测",
                            "category": "live",
                            "status": "ok",
                            "message": "订单侠京东转链测试通过！",
                            "sample_url": u,
                        })
                    else:
                        msg = (res.get("msg") if isinstance(res, dict) else str(res)) or "未知错误"
                        results.append({
                            "id": "live_ddx_jd",
                            "name": "订单侠 · 京东转链实测",
                            "category": "live",
                            "status": "error",
                            "message": f"订单侠京东返回失败：{msg}",
                        })
            except Exception as exc:
                results.append({"id": "live_ddx_jd", "name": "订单侠 · 京东转链实测", "category": "live", "status": "error", "message": f"网络请求失败：{exc}"})

        return results

    async def _probe_custom_api(self, cfg: Dict[str, str], test_jd_url: str) -> Dict[str, Any]:
        api_url = (cfg.get("custom_rebate_api_url") or "").strip()
        token = (cfg.get("custom_rebate_api_token") or "").strip()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        body_tpl = (cfg.get("custom_rebate_body_template") or "").strip()
        if body_tpl:
            rendered = (
                body_tpl.replace("{url}", test_jd_url)
                .replace("{text}", test_jd_url)
                .replace("{platform}", "jd")
                .replace("{token}", token)
            )
            try:
                payload = json.loads(rendered)
            except json.JSONDecodeError as exc:
                return {"id": "live_custom_api", "name": "自定义转链接口实测", "category": "live", "status": "error", "message": f"请求体 JSON 无效：{exc}"}
        else:
            payload = {"url": test_jd_url, "content": test_jd_url, "platform": "jd"}

        session = await self._get_session()
        try:
            async with session.post(
                api_url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                raw_text = await resp.text(errors="ignore")
                if not (200 <= resp.status < 300):
                    return {"id": "live_custom_api", "name": "自定义转链接口实测", "category": "live", "status": "error", "message": f"HTTP {resp.status}：{raw_text[:140]}"}
                try:
                    data = json.loads(raw_text)
                except json.JSONDecodeError:
                    return {"id": "live_custom_api", "name": "自定义转链接口实测", "category": "live", "status": "error", "message": f"接口未返回有效 JSON：{raw_text[:120]}"}
                rebate_url = _deep_find_first(data, ("rebate_url", "short_url", "shortURL", "click_url", "clickURL", "coupon_click_url", "url"))
                tpwd = _deep_find_first(data, ("tpwd", "tkl", "tao_pwd"))
                if rebate_url or tpwd:
                    return {
                        "id": "live_custom_api",
                        "name": "自定义转链接口实测",
                        "category": "live",
                        "status": "ok",
                        "message": "自定义接口连通并成功解析出转链结果！",
                        "sample_url": rebate_url,
                    }
                return {
                    "id": "live_custom_api",
                    "name": "自定义转链接口实测",
                    "category": "live",
                    "status": "error",
                    "message": f"接口返回 200 但未找到 url/short_url/tpwd 字段，原始响应：{raw_text[:140]}",
                }
        except Exception as exc:
            return {"id": "live_custom_api", "name": "自定义转链接口实测", "category": "live", "status": "error", "message": f"连接自定义接口失败：{exc}"}

    async def diagnose_config(
        self,
        cfg: Dict[str, Any],
        test_jd_url: str = "",
        test_tb_target: str = "",
        run_live_probes: bool = True,
    ) -> Dict[str, Any]:
        """执行返利配置全套体检：本地格式校验 + 并发在线接口实测。"""
        str_cfg = {k: str(v or "") for k, v in cfg.items()}
        checks = self.validate_config_format(str_cfg)

        jd_sample = (test_jd_url or "").strip() or self.DEFAULT_TEST_JD_URL
        tb_sample = (test_tb_target or "").strip() or self.DEFAULT_TEST_TB_ITEM_ID

        if run_live_probes:
            probe_tasks = []
            # 1. 京东联盟官方直连
            if all((str_cfg.get(k) or "").strip() for k in ("jd_union_app_key", "jd_union_app_secret", "jd_union_site_id")):
                probe_tasks.append(self._probe_jd_official(str_cfg, jd_sample))
            # 1b. 淘宝联盟官方直连
            _tbk_site, _tbk_adzone = self._tbk_ids_from_pid(str_cfg)
            if (
                (str_cfg.get("tbk_app_key") or "").strip()
                and (str_cfg.get("tbk_app_secret") or "").strip()
                and _tbk_adzone
            ):
                probe_tasks.append(self._probe_tbk_official(str_cfg, tb_sample))
            # 2. 折淘客 · 京东
            if (str_cfg.get("zhetaoke_appkey") or "").strip() and re.fullmatch(r"\d{5,20}", (str_cfg.get("jd_union_id") or "").strip()):
                probe_tasks.append(self._probe_zhetaoke_jd(str_cfg, jd_sample))
            # 3. 折淘客 · 淘宝
            if (
                (str_cfg.get("zhetaoke_appkey") or "").strip()
                and (str_cfg.get("zhetaoke_sid") or "").strip()
                and re.fullmatch(r"mm_\d+_\d+_\d+", (str_cfg.get("tb_pid") or "").strip())
            ):
                probe_tasks.append(self._probe_zhetaoke_tb(str_cfg, tb_sample))
            # 4. 订单侠
            if (str_cfg.get("dingdanxia_apikey") or "").strip():
                probe_tasks.append(self._probe_dingdanxia(str_cfg, jd_sample, tb_sample))
            # 5. 自定义转链接口
            if (str_cfg.get("custom_rebate_api_url") or "").strip().startswith(("http://", "https://")):
                probe_tasks.append(self._probe_custom_api(str_cfg, jd_sample))

            if probe_tasks:
                probe_results = await asyncio.gather(*probe_tasks, return_exceptions=True)
                for item in probe_results:
                    if isinstance(item, Exception):
                        checks.append({
                            "id": "live_probe_err",
                            "name": "在线探测异常",
                            "category": "live",
                            "status": "error",
                            "message": str(item),
                        })
                    elif isinstance(item, list):
                        checks.extend(item)
                    elif isinstance(item, dict):
                        checks.append(item)

        err_cnt = sum(1 for c in checks if c["status"] == "error")
        warn_cnt = sum(1 for c in checks if c["status"] == "warning")
        live_ok_cnt = sum(1 for c in checks if c["category"] == "live" and c["status"] == "ok")

        if err_cnt > 0:
            overall = "error"
            summary = f"发现 {err_cnt} 项配置或鉴权错误，请根据下方提示修正后再保存。"
        elif warn_cnt > 0:
            overall = "warning"
            summary = f"格式基本正确（{live_ok_cnt} 个在线通道已通过），另有 {warn_cnt} 项提示建议留意。"
        else:
            overall = "ok"
            summary = f"全部检测通过！共 {live_ok_cnt} 个在线返利通道实测可用，可以放心开启自动返利。"

        return {
            "overall": overall,
            "summary": summary,
            "checks": checks,
        }
