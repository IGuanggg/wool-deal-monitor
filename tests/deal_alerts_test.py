import os
import tempfile
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, patch

from src.auth_backup import DataBackupManager
from src.database import DatabaseManager
from src.monitor import SMZDMMonitor
from src.presets import DEAL_PRESETS
from src.xianbao_crawler import parse_deal_price


class DealAlertsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, {"SMZDM_DATA_DIR": directory.name})
        env.start()
        self.addCleanup(env.stop)
        self.path = str(self.root / "test.db")
        self.monitor = SMZDMMonitor(self.path)
        self.db = self.monitor.db
        self.sid = self.db.create_scheme(name="母婴", bark_url="test-key", feishu_webhook="https://example.org/bot")
        self.kid = self.db.add_keyword(self.sid, "试用")
        self.scheme = self.db.get_scheme(self.sid)

    def test_price_and_rules(self):
        for title, expected in [
            ("到手0元", 0), ("10元包邮", 10), ("20元试用", 20),
            ("领10元券", None), ("满100元免费领赠品", None), ("纸尿裤24片试用装", None),
        ]:
            with self.subTest(title=title):
                self.assertEqual(parse_deal_price("", title), expected)
        self.assertEqual(parse_deal_price(0, "原价20元"), 0)
        rule = DEAL_PRESETS[0]["keywords"][0]
        good = {"article_title": "天猫U先 纸尿裤试用装4片 券后1.9元"}
        self.assertEqual(self.monitor.filter_products([good], rule), [good])
        self.assertEqual(good["parsed_price"], 1.9)
        rejected = self.monitor.evaluate_product({"article_title": "宠物尿垫试用装"}, rule)
        self.assertIn("宠物", rejected["reason"])
        self.assertFalse(self.monitor.evaluate_product(good, {"price_max": 0})["accepted"])
        self.assertTrue(self.monitor.evaluate_product({"article_title": "0元试用"}, {"price_max": 0})["accepted"])

    async def test_restart_retries_only_failed_channel(self):
        product = {"article_id": "1", "article_title": "纸尿裤试用", "source": "smzdm"}
        self.monitor.fetch_products_multi_source = AsyncMock(return_value=[product])
        # The baseline must stay silent, including after a restart.
        await self.monitor.scan_scheme_once(self.sid)
        self.assertEqual(self.db.due_deliveries(self.sid), [])
        product = {**product, "article_id": "2"}
        self.monitor.fetch_products_multi_source = AsyncMock(return_value=[product])
        self.monitor.bark_notifier.send = AsyncMock(return_value=(True, ""))
        self.monitor.feishu_notifier.send_card = AsyncMock(side_effect=TimeoutError("超时"))
        await self.monitor.scan_scheme_once(self.sid)
        logs = self.db.get_recent_notification_logs(self.sid)
        self.assertEqual({(l["notification_type"], l["status"]) for l in logs}, {("bark", "success"), ("feishu", "failed")})
        self.assertEqual(next(l for l in logs if l["notification_type"] == "feishu")["awaiting_retry"], 1)
        self.assertEqual(self.db.due_deliveries(self.sid), [])
        restarted = SMZDMMonitor(self.path)
        restarted.bark_notifier.send = AsyncMock()
        restarted.feishu_notifier.send_card = AsyncMock(return_value=(True, ""))
        restarted.fetch_products_multi_source = AsyncMock(return_value=[product])
        with patch("src.database.time.time", return_value=time.time() + 60):
            await restarted.scan_scheme_once(self.sid)
        restarted.bark_notifier.send.assert_not_awaited()
        restarted.feishu_notifier.send_card.assert_awaited_once()
        self.assertEqual(len(self.db.get_recent_notification_logs(self.sid)), 3)
        self.assertFalse(any(l["awaiting_retry"] for l in self.db.get_recent_notification_logs(self.sid)))

    async def test_crash_after_insert_and_claim_expiry(self):
        product = {"article_id": "new", "article_title": "商品", "source": "smzdm"}
        self.db.add_product(self.sid, self.kid, product, ["feishu"])
        job = self.db.due_deliveries(self.sid)[0]
        self.assertTrue(self.db.claim_delivery(job))
        self.assertFalse(self.db.claim_delivery(job))
        restarted = SMZDMMonitor(self.path)
        restarted.feishu_notifier.send_card = AsyncMock(return_value=(True, ""))
        with patch("src.database.time.time", return_value=time.time() + 310):
            await restarted._deliver_scan(self.scheme, [])
        self.assertEqual(self.db.get_recent_notification_logs(self.sid)[0]["status"], "success")
        self.assertEqual(self.db.due_deliveries(self.sid), [])

    def test_expired_delivery(self):
        self.db.add_product(self.sid, self.kid, {"article_id": "old", "article_title": "过期试用"}, ["bark"])
        with patch("src.database.time.time", return_value=time.time() + 3601):
            self.assertEqual(self.db.due_deliveries(self.sid), [])
            self.assertEqual(self.db.due_deliveries(self.sid), [])
        logs = self.db.get_recent_notification_logs(self.sid)
        self.assertEqual(len(logs), 1)
        self.assertIn("时限", logs[0]["error_message"])

    async def test_password_only_conversion_and_card(self):
        target = "https://item.taobao.com/item.htm?id=123456789"
        converter = self.monitor.rebate_converter
        converter._tbk_call = AsyncMock(return_value={"data": {"coupon_short_tpwd": "￥Demo998877￥"}})
        cfg = dict(tbk_app_key="ak", tbk_app_secret="as", tb_pid="mm_111_222_333", rebate_enabled="true")
        result = await converter.convert_target(target, cfg)
        self.assertTrue(result["converted"])
        self.assertEqual(result["final_url"], "")
        product = dict(source="hxm5", article_url="https://example.org/story", extracted_links=[target])
        await converter.enrich_product_with_rebate(product, cfg)
        self.assertTrue(product["rebate_converted"])
        self.assertEqual(product["rebate_url"], "")
        self.assertEqual(product["article_url"], target)
        self.monitor.feishu_notifier.send_card = AsyncMock(return_value=(True, ""))
        await self.monitor._send_channel(self.scheme, product, "feishu", self.monitor._notification_routes(self.scheme)["feishu"])
        card = self.monitor.feishu_notifier.send_card.await_args.kwargs
        self.assertNotIn("返利", card["btn_text"])
        self.assertIn(result["tpwd"], card["markdown"])
        self.assertEqual(card["secondary_url"], "https://example.org/story")
        converter._tbk_call.return_value = {"data": {"coupon_short_url": "//s.click.taobao.com/demo"}}
        linked = await converter.convert_target(target, cfg)
        self.assertEqual(linked["final_url"], "https://s.click.taobao.com/demo")

    async def test_channel_payloads_match_sender_interfaces(self):
        self.db.update_global_settings({
            "dingtalk_webhook": "https://example.org/ding",
            "wxpusher_app_token": "demo", "wxpusher_uid": "user",
            "pushplus_enabled": "true", "pushplus_token": "demo",
            "wechat_mp_enabled": "true", "wechat_mp_appid": "demo", "wechat_mp_secret": "key",
            "wechat_mp_template_id": "template", "wechat_mp_openids": "user",
            "wx_mini_enabled": "true", "wx_mini_appid": "demo", "wx_mini_secret": "key",
            "wx_mini_template_id": "template", "wx_mini_openids": "user",
            "custom_webhook_enabled": "true", "custom_webhook_url": "https://example.org/hook",
        })
        scheme = {**self.scheme, "wechat_enabled": True, "wechat_targets": "group"}
        senders = {
            "bark": (self.monitor.bark_notifier, "send", (True, "")),
            "dingtalk": (self.monitor.notifier, "send_message", True),
            "wxpusher": (self.monitor.wxpusher_notifier, "send_markdown", True),
            "pushplus": (self.monitor.pushplus_notifier, "send_markdown", (True, "")),
            "wechat_mp": (self.monitor.wx_cloud_notifier, "send_mp_template", (True, "")),
            "feishu": (self.monitor.feishu_notifier, "send_card", (True, "")),
            "wx_mini": (self.monitor.wx_cloud_notifier, "send_mini_subscribe", (True, "")),
            "custom_webhook": (self.monitor.custom_webhook_notifier, "send_event", (True, "")),
            "wechat": (self.monitor.wechat_notifier, "send_message", True),
        }
        routes = self.monitor._notification_routes(scheme)
        self.assertEqual(set(routes), set(senders))
        with ExitStack() as stack:
            for channel, (sender, method, response) in senders.items():
                mocked = stack.enter_context(patch.object(sender, method, autospec=True, return_value=response))
                with self.subTest(channel=channel):
                    ok, _ = await self.monitor._send_channel(scheme, {"article_title": "试用"}, channel, routes[channel])
                    self.assertTrue(ok)
                    mocked.assert_awaited_once()

    def test_backup_preserves_routes_and_disabled_channel(self):
        self.db.create_scheme(name="数码", feishu_chat_id="group-b")
        self.db.create_scheme(name="静音", feishu_enabled=False)
        self.db.update_global_settings({"feishu_enabled": "true", "feishu_app_id": "app",
                                        "feishu_app_secret": "secret", "feishu_chat_id": "default"})
        original = {s["name"]: self.monitor._notification_routes(s).get("feishu") for s in self.db.get_schemes()}
        backup = DataBackupManager(self.db, self.root)
        bundle = backup.export_full_json()
        destination = SMZDMMonitor(str(self.root / "restored.db"))
        DataBackupManager(destination.db, self.root).import_full_json(bundle, "replace")
        restored = {s["name"]: destination._notification_routes(s).get("feishu") for s in destination.db.get_schemes()}
        self.assertEqual(restored, original)
        self.assertEqual(restored["数码"]["chat_id"], "group-b")
        self.assertIsNone(restored["静音"])

    def test_migrate_only_old_preset(self):
        sid = self.db.create_scheme(name=DEAL_PRESETS[0]["name"], category="baby_trial")
        old_terms = "成人|老人|宠物|狗|猫|整箱|囤货|6包|8包"
        self.db.add_keyword(sid, "纸尿裤 试用", exclude_words=old_terms)
        self.db.add_keyword(sid, "拉拉裤 试用", exclude_words="猫|我自定义的词")
        with self.db.connect() as conn:
            conn.execute("PRAGMA user_version=0")
        migrated = DatabaseManager(self.path)
        rules = {r["keyword"]: r["exclude_words"] for r in migrated.get_keywords(sid)}
        self.assertIn("猫用", rules["纸尿裤 试用"])
        self.assertEqual(rules["拉拉裤 试用"], "猫|我自定义的词")

    def test_env_override_in_notification_routes(self):
        sid = self.db.create_scheme(name="环境变量路由测试")
        scheme = self.db.get_scheme(sid)
        with patch.dict(
            os.environ,
            {
                "MONITOR_FEISHU_ENABLED": "true",
                "MONITOR_FEISHU_WEBHOOK": "https://open.feishu.cn/open-apis/bot/v2/hook/env-demo",
                "MONITOR_BARK_URL": "env-bark-key",
            },
        ):
            routes = self.monitor._notification_routes(scheme)
        self.assertEqual(routes["feishu"]["webhook"], "https://open.feishu.cn/open-apis/bot/v2/hook/env-demo")
        self.assertEqual(routes["bark"]["bark_url_or_keys"], "env-bark-key")

    async def test_source_health_and_per_source_baseline_recovery(self):
        self.db.update_global_settings({"xianbao_enabled": "false", "hxm5_enabled": "true"})
        self.monitor.bark_notifier.send = AsyncMock(return_value=(True, ""))
        self.monitor.feishu_notifier.send_card = AsyncMock(return_value=(True, ""))

        # Run 1: smzdm succeeds (1 item), hxm5 fails (network error) -> smzdm silently baselined, hxm5 records 1 failure
        self.monitor.fetch_smzdm_products = AsyncMock(
            return_value=[{"article_id": "smzdm_old", "article_title": "试用旧品", "source": "smzdm"}]
        )
        with patch("src.monitor.Hxm5Crawler.fetch_search", new=AsyncMock(side_effect=RuntimeError("中转超时"))):
            await self.monitor.scan_scheme_once(self.sid)

        health1 = {h["source"]: h for h in self.db.get_source_health(self.sid, ["smzdm", "hxm5", "xianbao"])}
        self.assertEqual(health1["smzdm"]["last_status"], "ok")
        self.assertEqual(health1["smzdm"]["consecutive_failures"], 0)
        self.assertEqual(health1["hxm5"]["last_status"], "error")
        self.assertEqual(health1["hxm5"]["consecutive_failures"], 1)
        self.assertTrue(health1["hxm5"]["never_succeeded"])
        self.assertEqual(health1["xianbao"]["last_status"], "never")
        self.monitor.feishu_notifier.send_card.assert_not_awaited()

        # Run 2: smzdm returns empty (status='empty'), hxm5 recovers with historical item -> hxm5 silently establishes its own baseline (no flood!)
        self.monitor.fetch_smzdm_products = AsyncMock(return_value=[])
        with patch(
            "src.monitor.Hxm5Crawler.fetch_search",
            new=AsyncMock(return_value=[{"article_id": "hxm5_old_1", "article_title": "线报屋历史旧品", "source": "hxm5"}]),
        ):
            await self.monitor.scan_scheme_once(self.sid)

        health2 = {h["source"]: h for h in self.db.get_source_health(self.sid, ["smzdm", "hxm5"])}
        self.assertEqual(health2["smzdm"]["last_status"], "empty")
        self.assertEqual(health2["hxm5"]["last_status"], "ok")
        self.assertEqual(health2["hxm5"]["consecutive_failures"], 0)
        self.assertFalse(health2["hxm5"]["never_succeeded"])
        self.monitor.feishu_notifier.send_card.assert_not_awaited()

        # Run 3: hxm5 finds a genuinely new item -> pushes immediately!
        with patch(
            "src.monitor.Hxm5Crawler.fetch_search",
            new=AsyncMock(return_value=[
                {"article_id": "hxm5_old_1", "article_title": "线报屋历史旧品", "source": "hxm5"},
                {"article_id": "hxm5_new_2", "article_title": "线报屋最新试用", "source": "hxm5"},
            ]),
        ):
            await self.monitor.scan_scheme_once(self.sid)

        self.monitor.feishu_notifier.send_card.assert_awaited_once()
        self.monitor.bark_notifier.send.assert_awaited_once()
