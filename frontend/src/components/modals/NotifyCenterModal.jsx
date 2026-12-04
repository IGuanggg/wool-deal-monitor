import React, { useState, useEffect } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "@/components/ui/select";
import {
  useGlobalSettings,
  useUpdateSettings,
  useTestBark,
  useTestWebhook,
  useTestFeishu,
  useTestWxPusher,
  useTestPushPlus,
  useTestWechatMP,
  useTestWxMini,
  useTestCustomWebhook,
} from "@/helpers/api";
import { Bell, Smartphone, MessageSquare, Puzzle, Send } from "lucide-react";
import { toast } from "sonner";

const TABS = [
  { id: "bark", label: "📱 Bark (iOS)", icon: Smartphone },
  { id: "feishu", label: "🐦 飞书推送", icon: Send },
  { id: "dingtalk", label: "💬 钉钉机器人", icon: Bell },
  { id: "mp", label: "📢 公众号推送", icon: MessageSquare },
  { id: "mini", label: "🧩 小程序推送", icon: Puzzle },
];

function asBool(v, fallback = false) {
  if (v === undefined || v === null || v === "") return fallback;
  return ["true", "1", "yes", "on"].includes(String(v).toLowerCase());
}

export default function NotifyCenterModal({ initialTab = "bark", onClose }) {
  const { data: settings } = useGlobalSettings();
  const updateMut = useUpdateSettings();

  const testBarkMut = useTestBark();
  const testDingtalkMut = useTestWebhook();
  const testFeishuMut = useTestFeishu();
  const testWxPusherMut = useTestWxPusher();
  const testPushPlusMut = useTestPushPlus();
  const testWechatMPMut = useTestWechatMP();
  const testWxMiniMut = useTestWxMini();
  const testCustomWhMut = useTestCustomWebhook();

  const [tab, setTab] = useState(initialTab || "bark");
  const [form, setForm] = useState({
    // Bark
    bark_enabled: true,
    bark_url: "",
    bark_group: "好价羊毛监控",
    bark_level: "timeSensitive",
    bark_sound: "",
    // Feishu
    feishu_enabled: false,
    feishu_webhook: "",
    feishu_secret: "",
    feishu_app_id: "",
    feishu_app_secret: "",
    feishu_chat_id: "",
    // DingTalk
    dingtalk_webhook: "",
    dingtalk_secret: "",
    // Official Account (WxPusher + PushPlus + Official MP Template)
    wxpusher_app_token: "",
    wxpusher_uid: "",
    pushplus_enabled: false,
    pushplus_token: "",
    wechat_mp_enabled: false,
    wechat_mp_appid: "",
    wechat_mp_secret: "",
    wechat_mp_template_id: "",
    wechat_mp_openids: "",
    wechat_mp_data_template: "",
    wechat_mp_mini_appid: "",
    wechat_mp_mini_page: "",
    // Mini Program (Subscribe Message + Custom Cloud Function Webhook)
    wx_mini_enabled: false,
    wx_mini_appid: "",
    wx_mini_secret: "",
    wx_mini_template_id: "",
    wx_mini_openids: "",
    wx_mini_page: "pages/index/index",
    wx_mini_data_template: "",
    custom_webhook_enabled: false,
    custom_webhook_url: "",
    custom_webhook_secret: "",
  });

  useEffect(() => {
    if (!settings) return;
    const val = (k, def = "") => settings[k]?.value ?? def;
    setForm({
      bark_enabled: asBool(val("bark_enabled", "true"), true),
      bark_url: val("bark_url"),
      bark_group: val("bark_group", "好价羊毛监控"),
      bark_level: val("bark_level", "timeSensitive"),
      bark_sound: val("bark_sound"),

      feishu_enabled: asBool(val("feishu_enabled"), false),
      feishu_webhook: val("feishu_webhook"),
      feishu_secret: val("feishu_secret"),
      feishu_app_id: val("feishu_app_id"),
      feishu_app_secret: val("feishu_app_secret"),
      feishu_chat_id: val("feishu_chat_id"),

      dingtalk_webhook: val("dingtalk_webhook"),
      dingtalk_secret: val("dingtalk_secret"),

      wxpusher_app_token: val("wxpusher_app_token"),
      wxpusher_uid: val("wxpusher_uid"),
      pushplus_enabled: asBool(val("pushplus_enabled"), false),
      pushplus_token: val("pushplus_token"),
      wechat_mp_enabled: asBool(val("wechat_mp_enabled"), false),
      wechat_mp_appid: val("wechat_mp_appid"),
      wechat_mp_secret: val("wechat_mp_secret"),
      wechat_mp_template_id: val("wechat_mp_template_id"),
      wechat_mp_openids: val("wechat_mp_openids"),
      wechat_mp_data_template: val("wechat_mp_data_template"),
      wechat_mp_mini_appid: val("wechat_mp_mini_appid"),
      wechat_mp_mini_page: val("wechat_mp_mini_page"),

      wx_mini_enabled: asBool(val("wx_mini_enabled"), false),
      wx_mini_appid: val("wx_mini_appid"),
      wx_mini_secret: val("wx_mini_secret"),
      wx_mini_template_id: val("wx_mini_template_id"),
      wx_mini_openids: val("wx_mini_openids"),
      wx_mini_page: val("wx_mini_page", "pages/index/index"),
      wx_mini_data_template: val("wx_mini_data_template"),
      custom_webhook_enabled: asBool(val("custom_webhook_enabled"), false),
      custom_webhook_url: val("custom_webhook_url"),
      custom_webhook_secret: val("custom_webhook_secret"),
    });
  }, [settings]);

  async function handleSave(e) {
    e.preventDefault();
    try {
      await updateMut.mutateAsync(form);
      toast.success("推送渠道配置已保存并立即生效");
      onClose();
    } catch (err) {
      toast.error(`保存失败：${err.message}`);
    }
  }

  async function runTest(fn) {
    try {
      const res = await fn();
      if (res.success) toast.success(res.message || "测试发送成功");
      else toast.warning(res.message || "测试发送失败");
    } catch (err) {
      toast.error(`测试异常：${err.message}`);
    }
  }

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>全渠道实时推送配置中心</DialogTitle>
          <DialogDescription>
            在此配置的推送通道默认对所有启用方案生效；可同时开启多个通道（如个人 iPhone 用 Bark + 家庭群用钉钉 + 公众号/小程序分发）。
          </DialogDescription>
        </DialogHeader>

        {/* Channel Tabs */}
        <div className="flex flex-wrap gap-1.5 border-b border-border pb-3">
          {TABS.map((t) => (
            <Button
              key={t.id}
              type="button"
              size="sm"
              variant={tab === t.id ? "default" : "outline"}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </Button>
          ))}
        </div>

        <form onSubmit={handleSave} className="flex flex-col gap-4">
          {/* ==================== TAB 1: BARK ==================== */}
          {tab === "bark" && (
            <div className="flex flex-col gap-3">
              <div className="flex items-center justify-between rounded-lg border border-border bg-muted/20 p-3">
                <div>
                  <strong className="text-sm">启用 Bark 推送（iPhone 首选）</strong>
                  <p className="text-xs text-muted-foreground">App Store 免费下载 Bark，复制 Key 填入即可秒级收通知，点通知直跳下单页。</p>
                </div>
                <Switch
                  checked={form.bark_enabled}
                  onCheckedChange={(v) => setForm({ ...form, bark_enabled: v })}
                />
              </div>

              <div className="grid gap-2">
                <Label>Bark Key 或完整服务地址（多个设备用英文逗号分隔）</Label>
                <Input
                  value={form.bark_url}
                  onChange={(e) => setForm({ ...form, bark_url: e.target.value })}
                  placeholder="例如: aBcDeFgHiJkLmN 或 https://api.day.app/aBcDeFgHiJkLmN"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="grid gap-2">
                  <Label>通知分组名称</Label>
                  <Input
                    value={form.bark_group}
                    onChange={(e) => setForm({ ...form, bark_group: e.target.value })}
                    placeholder="好价羊毛监控"
                  />
                </div>
                <div className="grid gap-2">
                  <Label>通知时效级别</Label>
                  <Select value={form.bark_level} onValueChange={(v) => setForm({ ...form, bark_level: v })}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="timeSensitive">时效性通知（突破专注模式）</SelectItem>
                      <SelectItem value="active">默认亮屏提醒</SelectItem>
                      <SelectItem value="passive">静默通知</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="flex justify-end">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={testBarkMut.isPending}
                  onClick={() => {
                    if (!form.bark_url.trim()) return toast.warning("请先填写 Bark Key 或 URL");
                    runTest(() =>
                      testBarkMut.mutateAsync({
                        bark_url: form.bark_url,
                        group: form.bark_group,
                        level: form.bark_level,
                        sound: form.bark_sound,
                      })
                    );
                  }}
                >
                  <Send size={14} /> {testBarkMut.isPending ? "发送中..." : "测试 Bark 推送"}
                </Button>
              </div>
            </div>
          )}

          {/* ==================== TAB 1B: FEISHU ==================== */}
          {tab === "feishu" && (
            <div className="flex max-h-[420px] flex-col gap-3.5 overflow-y-auto pr-1">
              <div className="flex items-center justify-between rounded-lg border border-border bg-muted/20 p-3">
                <div>
                  <strong className="text-sm">启用飞书推送（支持应用直发 + 群机器人 Webhook）</strong>
                  <p className="text-xs text-muted-foreground">
                    发送 interactive 富文本卡片（带返利/直达主按钮与原线报次按钮）。两种模式同时配置时优先走应用直发；也可在单个方案里单独指定分群 chat_id 或专属 Webhook。
                  </p>
                </div>
                <Switch
                  checked={form.feishu_enabled}
                  onCheckedChange={(v) => setForm({ ...form, feishu_enabled: v })}
                />
              </div>

              {/* 飞书方式一：应用直发 */}
              <div className="flex flex-col gap-2.5 rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <strong className="text-sm">模式一：飞书自建应用直发（优先，支持多方案分群）</strong>
                    <p className="text-xs text-muted-foreground">
                      在飞书开放平台创建自建应用，开启机器人能力与 `im:message:send_as_bot` 权限，并把应用拉入目标群。
                    </p>
                  </div>
                  <Badge variant="secondary">推荐</Badge>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="grid gap-1">
                    <Label className="text-xs">应用 AppID</Label>
                    <Input
                      value={form.feishu_app_id}
                      onChange={(e) => setForm({ ...form, feishu_app_id: e.target.value })}
                      placeholder="cli_xxxxxxxxxxxxxxxx"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">应用 AppSecret</Label>
                    <Input
                      type="password"
                      value={form.feishu_app_secret}
                      onChange={(e) => setForm({ ...form, feishu_app_secret: e.target.value })}
                      placeholder="AppSecret"
                    />
                  </div>
                  <div className="col-span-2 grid gap-1">
                    <Label className="text-xs">默认接收群 Chat ID（各方案可单独覆写）</Label>
                    <Input
                      value={form.feishu_chat_id}
                      onChange={(e) => setForm({ ...form, feishu_chat_id: e.target.value })}
                      placeholder="oc_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                    />
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={testFeishuMut.isPending}
                    onClick={() => {
                      if (!form.feishu_app_id.trim() || !form.feishu_app_secret.trim() || !form.feishu_chat_id.trim()) {
                        return toast.warning("请先填写飞书 AppID、AppSecret 和接收群 Chat ID");
                      }
                      runTest(() =>
                        testFeishuMut.mutateAsync({
                          app_id: form.feishu_app_id,
                          app_secret: form.feishu_app_secret,
                          chat_id: form.feishu_chat_id,
                        })
                      );
                    }}
                  >
                    <Send size={14} /> {testFeishuMut.isPending ? "发送中..." : "测试应用直发"}
                  </Button>
                </div>
              </div>

              {/* 飞书方式二：群自定义机器人 Webhook */}
              <div className="flex flex-col gap-2.5 rounded-lg border border-border bg-muted/15 p-3">
                <div>
                  <strong className="text-sm">模式二：飞书群自定义机器人 Webhook</strong>
                  <p className="text-xs text-muted-foreground">
                    在飞书群「设置 → 群机器人 → 添加自定义机器人」获取 Webhook；如勾选签名校验，请同步填写签名密钥。
                  </p>
                </div>
                <div className="grid gap-2">
                  <div className="grid gap-1">
                    <Label className="text-xs">群机器人 Webhook URL</Label>
                    <Input
                      value={form.feishu_webhook}
                      onChange={(e) => setForm({ ...form, feishu_webhook: e.target.value })}
                      placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..."
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">签名密钥 Secret（未勾选签名校验可留空）</Label>
                    <Input
                      type="password"
                      value={form.feishu_secret}
                      onChange={(e) => setForm({ ...form, feishu_secret: e.target.value })}
                      placeholder="飞书机器人安全设置里的签名校验密钥"
                    />
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={testFeishuMut.isPending}
                    onClick={() => {
                      if (!form.feishu_webhook.trim()) {
                        return toast.warning("请先填写飞书群机器人 Webhook URL");
                      }
                      runTest(() =>
                        testFeishuMut.mutateAsync({
                          webhook: form.feishu_webhook,
                          secret: form.feishu_secret,
                        })
                      );
                    }}
                  >
                    <Send size={14} /> {testFeishuMut.isPending ? "发送中..." : "测试群机器人"}
                  </Button>
                </div>
              </div>
            </div>
          )}

          {/* ==================== TAB 2: DINGTALK ==================== */}
          {tab === "dingtalk" && (
            <div className="flex flex-col gap-3">
              <p className="rounded-lg border border-border bg-muted/20 p-3 text-xs text-muted-foreground">
                在钉钉群「智能群助手 → 添加自定义机器人」获取 Webhook 地址，安全设置推荐勾选「加签」并填入 SEC 开头的密钥。推送采用图文 ActionCard 卡片，带一键领券按钮。
              </p>
              <div className="grid gap-2">
                <Label>钉钉机器人 Webhook URL</Label>
                <Input
                  value={form.dingtalk_webhook}
                  onChange={(e) => setForm({ ...form, dingtalk_webhook: e.target.value })}
                  placeholder="https://oapi.dingtalk.com/robot/send?access_token=..."
                />
              </div>
              <div className="grid gap-2">
                <Label>加签密钥 Secret（推荐填写，SEC...）</Label>
                <Input
                  value={form.dingtalk_secret}
                  onChange={(e) => setForm({ ...form, dingtalk_secret: e.target.value })}
                  placeholder="SECxxxxxxxxxxxxxxxx"
                />
              </div>
              <div className="flex justify-end">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={testDingtalkMut.isPending}
                  onClick={() => {
                    if (!form.dingtalk_webhook.trim()) return toast.warning("请先填写钉钉 Webhook URL");
                    runTest(() =>
                      testDingtalkMut.mutateAsync({
                        webhook_url: form.dingtalk_webhook,
                        secret: form.dingtalk_secret,
                      })
                    );
                  }}
                >
                  <Send size={14} /> {testDingtalkMut.isPending ? "发送中..." : "测试钉钉推送"}
                </Button>
              </div>
            </div>
          )}

          {/* ==================== TAB 3: OFFICIAL ACCOUNT ==================== */}
          {tab === "mp" && (
            <div className="flex max-h-[420px] flex-col gap-4 overflow-y-auto pr-1">
              {/* 3A: 免开发平台 */}
              <div className="flex flex-col gap-3 rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <strong className="text-sm">方式一：免开发现成公众号平台（个人自用最快）</strong>
                    <p className="text-xs text-muted-foreground">无需注册公众号，扫码关注 WxPusher 或 PushPlus 服务号即可微信收图文通知。</p>
                  </div>
                  <Badge variant="secondary">个人推荐</Badge>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div className="grid gap-1.5">
                    <Label className="text-xs">WxPusher AppToken</Label>
                    <Input
                      value={form.wxpusher_app_token}
                      onChange={(e) => setForm({ ...form, wxpusher_app_token: e.target.value })}
                      placeholder="AT_xxxxxxxx"
                    />
                  </div>
                  <div className="grid gap-1.5">
                    <Label className="text-xs">WxPusher UID（逗号分隔多个）</Label>
                    <Input
                      value={form.wxpusher_uid}
                      onChange={(e) => setForm({ ...form, wxpusher_uid: e.target.value })}
                      placeholder="UID_xxxxxxxx"
                    />
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={testWxPusherMut.isPending}
                    onClick={() => {
                      if (!form.wxpusher_app_token.trim() || !form.wxpusher_uid.trim()) {
                        return toast.warning("请填写 WxPusher AppToken 和 UID");
                      }
                      runTest(() =>
                        testWxPusherMut.mutateAsync({
                          app_token: form.wxpusher_app_token,
                          uid: form.wxpusher_uid,
                        })
                      );
                    }}
                  >
                    测试 WxPusher
                  </Button>
                </div>

                <div className="mt-1 flex items-center justify-between border-t border-border pt-2">
                  <Label className="text-xs">同时启用 PushPlus 公众号推送</Label>
                  <Switch
                    checked={form.pushplus_enabled}
                    onCheckedChange={(v) => setForm({ ...form, pushplus_enabled: v })}
                  />
                </div>
                {form.pushplus_enabled && (
                  <div className="flex gap-2">
                    <Input
                      value={form.pushplus_token}
                      onChange={(e) => setForm({ ...form, pushplus_token: e.target.value })}
                      placeholder="PushPlus Token"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={testPushPlusMut.isPending}
                      onClick={() => {
                        if (!form.pushplus_token.trim()) return toast.warning("请填写 PushPlus Token");
                        runTest(() => testPushPlusMut.mutateAsync({ token: form.pushplus_token }));
                      }}
                    >
                      测试
                    </Button>
                  </div>
                )}
              </div>

              {/* 3B: 自有微信公众号官方接口 */}
              <div className="flex flex-col gap-3 rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <strong className="text-sm">方式二：自有微信公众号官方模板消息</strong>
                    <p className="text-xs text-muted-foreground">对接微信官方服务号或测试号 API，支持点击公众号卡片直接跳商品页或关联小程序。</p>
                  </div>
                  <Switch
                    checked={form.wechat_mp_enabled}
                    onCheckedChange={(v) => setForm({ ...form, wechat_mp_enabled: v })}
                  />
                </div>

                {form.wechat_mp_enabled && (
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="grid gap-1">
                      <Label className="text-xs">公众号 AppID</Label>
                      <Input
                        value={form.wechat_mp_appid}
                        onChange={(e) => setForm({ ...form, wechat_mp_appid: e.target.value })}
                        placeholder="wx..."
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">公众号 AppSecret</Label>
                      <Input
                        type="password"
                        value={form.wechat_mp_secret}
                        onChange={(e) => setForm({ ...form, wechat_mp_secret: e.target.value })}
                        placeholder="AppSecret"
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">模板消息 ID (template_id)</Label>
                      <Input
                        value={form.wechat_mp_template_id}
                        onChange={(e) => setForm({ ...form, wechat_mp_template_id: e.target.value })}
                        placeholder="模板 ID"
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">接收人 OpenID（逗号分隔）</Label>
                      <Input
                        value={form.wechat_mp_openids}
                        onChange={(e) => setForm({ ...form, wechat_mp_openids: e.target.value })}
                        placeholder="oXXXX..."
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">关联跳转小程序 AppID（可选）</Label>
                      <Input
                        value={form.wechat_mp_mini_appid}
                        onChange={(e) => setForm({ ...form, wechat_mp_mini_appid: e.target.value })}
                        placeholder="留空则默认跳转 H5 商品链接"
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">关联小程序页面路径（可选）</Label>
                      <Input
                        value={form.wechat_mp_mini_page}
                        onChange={(e) => setForm({ ...form, wechat_mp_mini_page: e.target.value })}
                        placeholder="pages/deal/detail?id={id}&url={url}"
                      />
                    </div>
                    <div className="col-span-2 grid gap-1">
                      <Label className="text-xs">自定义模板字段映射 JSON（留空自动适配常见字段）</Label>
                      <Input
                        value={form.wechat_mp_data_template}
                        onChange={(e) => setForm({ ...form, wechat_mp_data_template: e.target.value })}
                        placeholder='例如: {"thing1":"{title}","amount2":"{price}","thing3":"{mall}","time4":"{time}"}'
                      />
                    </div>
                    <div className="col-span-2 flex justify-end">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={testWechatMPMut.isPending}
                        onClick={() =>
                          runTest(() =>
                            testWechatMPMut.mutateAsync({
                              appid: form.wechat_mp_appid,
                              secret: form.wechat_mp_secret,
                              template_id: form.wechat_mp_template_id,
                              openids: form.wechat_mp_openids,
                              data_template: form.wechat_mp_data_template,
                              mini_appid: form.wechat_mp_mini_appid,
                              mini_page: form.wechat_mp_mini_page,
                            })
                          )
                        }
                      >
                        测试公众号模板消息
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ==================== TAB 4: MINI PROGRAM ==================== */}
          {tab === "mini" && (
            <div className="flex max-h-[420px] flex-col gap-4 overflow-y-auto pr-1">
              {/* 4A: 小程序云函数/后端 Webhook */}
              <div className="flex flex-col gap-3 rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <strong className="text-sm">方式一：小程序云函数 / 业务后端 Webhook 回调（多用户推荐）</strong>
                    <p className="text-xs text-muted-foreground">
                      抓取到新好价时实时向你的小程序后端 POST 标准结构化商品 JSON（带 HMAC 签名），方便入库展示并按用户订阅额度批量下发通知。
                    </p>
                  </div>
                  <Switch
                    checked={form.custom_webhook_enabled}
                    onCheckedChange={(v) => setForm({ ...form, custom_webhook_enabled: v })}
                  />
                </div>
                {form.custom_webhook_enabled && (
                  <div className="grid gap-2">
                    <div className="grid gap-1">
                      <Label className="text-xs">Webhook 接收 URL (HTTP POST)</Label>
                      <Input
                        value={form.custom_webhook_url}
                        onChange={(e) => setForm({ ...form, custom_webhook_url: e.target.value })}
                        placeholder="https://your-miniprogram-api.com/webhook/deals"
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">HMAC-SHA256 签名密钥（可选，请求头 X-Monitor-Signature）</Label>
                      <Input
                        value={form.custom_webhook_secret}
                        onChange={(e) => setForm({ ...form, custom_webhook_secret: e.target.value })}
                        placeholder="选填签名密钥"
                      />
                    </div>
                    <div className="flex justify-end">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={testCustomWhMut.isPending}
                        onClick={() =>
                          runTest(() =>
                            testCustomWhMut.mutateAsync({
                              webhook_url: form.custom_webhook_url,
                              secret: form.custom_webhook_secret,
                            })
                          )
                        }
                      >
                        测试 Webhook 回调
                      </Button>
                    </div>
                  </div>
                )}
              </div>

              {/* 4B: 微信小程序官方订阅消息直推 */}
              <div className="flex flex-col gap-3 rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <strong className="text-sm">方式二：微信小程序官方订阅消息直推 (subscribeMessage.send)</strong>
                    <p className="text-xs text-muted-foreground">
                      直接调用微信服务端接口向指定 OpenID 发送订阅消息，内置字段长度自动截断（防 47003 参数错误）。需小程序端用户提前点击授权订阅。
                    </p>
                  </div>
                  <Switch
                    checked={form.wx_mini_enabled}
                    onCheckedChange={(v) => setForm({ ...form, wx_mini_enabled: v })}
                  />
                </div>

                {form.wx_mini_enabled && (
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="grid gap-1">
                      <Label className="text-xs">小程序 AppID</Label>
                      <Input
                        value={form.wx_mini_appid}
                        onChange={(e) => setForm({ ...form, wx_mini_appid: e.target.value })}
                        placeholder="wx..."
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">小程序 AppSecret</Label>
                      <Input
                        type="password"
                        value={form.wx_mini_secret}
                        onChange={(e) => setForm({ ...form, wx_mini_secret: e.target.value })}
                        placeholder="AppSecret"
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">订阅消息模板 ID</Label>
                      <Input
                        value={form.wx_mini_template_id}
                        onChange={(e) => setForm({ ...form, wx_mini_template_id: e.target.value })}
                        placeholder="模板 ID"
                      />
                    </div>
                    <div className="grid gap-1">
                      <Label className="text-xs">接收用户 OpenID（逗号分隔）</Label>
                      <Input
                        value={form.wx_mini_openids}
                        onChange={(e) => setForm({ ...form, wx_mini_openids: e.target.value })}
                        placeholder="oXXXX..."
                      />
                    </div>
                    <div className="col-span-2 grid gap-1">
                      <Label className="text-xs">点击卡片跳转小程序路径（支持 {"{id}"} {"{url}"} 占位符）</Label>
                      <Input
                        value={form.wx_mini_page}
                        onChange={(e) => setForm({ ...form, wx_mini_page: e.target.value })}
                        placeholder="pages/deal/detail?id={id}&url={url}"
                      />
                    </div>
                    <div className="col-span-2 grid gap-1">
                      <Label className="text-xs">订阅模板字段 JSON（请对照小程序后台模板参数名填写）</Label>
                      <Input
                        value={form.wx_mini_data_template}
                        onChange={(e) => setForm({ ...form, wx_mini_data_template: e.target.value })}
                        placeholder='默认: {"thing1":"{title}","amount2":"{price}","thing3":"{mall}","time4":"{time}"}'
                      />
                    </div>
                    <div className="col-span-2 flex justify-end">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={testWxMiniMut.isPending}
                        onClick={() =>
                          runTest(() =>
                            testWxMiniMut.mutateAsync({
                              appid: form.wx_mini_appid,
                              secret: form.wx_mini_secret,
                              template_id: form.wx_mini_template_id,
                              openids: form.wx_mini_openids,
                              page: form.wx_mini_page,
                              data_template: form.wx_mini_data_template,
                            })
                          )
                        }
                      >
                        测试小程序订阅推送
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          <DialogFooter className="mt-2">
            <Button type="button" variant="outline" onClick={onClose}>取消</Button>
            <Button type="submit" disabled={updateMut.isPending}>
              {updateMut.isPending ? "保存中..." : "保存全部推送设置"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
