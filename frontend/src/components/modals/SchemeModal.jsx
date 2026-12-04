import React, { useState } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "@/components/ui/select";

const CATEGORY_OPTIONS = [
  { value: "baby_trial", label: "🍼 母婴试用羊毛" },
  { value: "baby_regular", label: "👶 母婴正装囤货" },
  { value: "daily_home", label: "🏠 日百家清 & 全站白菜" },
  { value: "food_drink", label: "🥛 牛奶生鲜 & 零食茶饮" },
  { value: "digital_appliance", label: "💻 数码存储 & 母婴家电" },
  { value: "custom", label: "🏷️ 自定义品类" },
];

const DEFAULT_SCHEME = {
  name: "",
  description: "",
  category: "baby_trial",
  keyword: "",
  refresh_interval: 90,
  bark_enabled: true,
  bark_url: "",
  dingtalk_webhook: "",
  dingtalk_secret: "",
  feishu_enabled: true,
  feishu_webhook: "",
  feishu_chat_id: "",
  wxpusher_enabled: true,
  wxpusher_app_token: "",
  wxpusher_uid: "",
  mp_enabled: true,
  mini_enabled: true,
  wechat_enabled: false,
  wechat_account_id: "",
  wechat_targets: "",
  is_active: true,
};

export default function SchemeModal({ mode, initial, onSubmit, onClose }) {
  const isCreate = mode === "create";
  const [form, setForm] = useState({
    ...DEFAULT_SCHEME,
    ...(initial || {}),
    bark_enabled: initial?.bark_enabled === undefined ? true : Boolean(initial.bark_enabled),
    feishu_enabled: initial?.feishu_enabled === undefined ? true : Boolean(initial.feishu_enabled),
    wxpusher_enabled: initial?.wxpusher_enabled === undefined ? true : Boolean(initial.wxpusher_enabled),
    mp_enabled: initial?.mp_enabled === undefined ? true : Boolean(initial.mp_enabled),
    mini_enabled: initial?.mini_enabled === undefined ? true : Boolean(initial.mini_enabled),
  });
  const [showCustomOverride, setShowCustomOverride] = useState(
    Boolean(
      initial?.bark_url
      || initial?.dingtalk_webhook
      || initial?.feishu_chat_id
      || initial?.feishu_webhook
    )
  );

  const title = isCreate ? "新建监控方案" : "编辑监控方案";

  function submitForm(event) {
    event.preventDefault();
    const payload = {
      ...form,
      name: String(form.name || "").trim(),
      description: String(form.description || "").trim(),
      category: form.category || "custom",
      refresh_interval: Math.max(20, Number(form.refresh_interval || 90)),
      bark_enabled: Boolean(form.bark_enabled),
      bark_url: showCustomOverride ? String(form.bark_url || "").trim() : "",
      dingtalk_webhook: showCustomOverride ? String(form.dingtalk_webhook || "").trim() : "",
      dingtalk_secret: showCustomOverride ? String(form.dingtalk_secret || "").trim() : "",
      feishu_enabled: Boolean(form.feishu_enabled),
      feishu_chat_id: showCustomOverride ? String(form.feishu_chat_id || "").trim() : "",
      feishu_webhook: showCustomOverride ? String(form.feishu_webhook || "").trim() : "",
      wxpusher_enabled: Boolean(form.wxpusher_enabled),
      mp_enabled: Boolean(form.mp_enabled),
      mini_enabled: Boolean(form.mini_enabled),
    };
    if (isCreate) {
      payload.keyword = String(form.keyword || "").trim();
    } else {
      delete payload.keyword;
    }
    onSubmit(payload);
  }

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submitForm} className="grid grid-cols-2 gap-3.5">
          <div className="col-span-2 grid gap-1.5">
            <Label>方案名称</Label>
            <Input
              required
              pattern=".*\S.*"
              placeholder="例如: 🍼 纸尿裤试用车 / 💻 NAS硬盘好价"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>

          <div className="grid gap-1.5">
            <Label>所属品类分组</Label>
            <Select value={form.category || "custom"} onValueChange={(v) => setForm({ ...form, category: v })}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                {CATEGORY_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>{opt.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="grid gap-1.5">
            <Label>轮询间隔（秒，建议 60~300）</Label>
            <Input
              type="number"
              min="20"
              max="3600"
              value={form.refresh_interval}
              onChange={(e) => setForm({ ...form, refresh_interval: Number(e.target.value) })}
            />
          </div>

          <div className="col-span-2 grid gap-1.5">
            <Label>方案说明（选填）</Label>
            <Input
              value={form.description || ""}
              placeholder="备注该方案监控的目标商品与价格策略"
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </div>

          {isCreate && (
            <div className="col-span-2 grid gap-1.5">
              <Label>初始关键词（创建后可继续添加多个关键词并设价格上限）</Label>
              <Input
                required
                pattern=".*\S.*"
                placeholder="例如: 纸尿裤 试用"
                value={form.keyword || ""}
                onChange={(e) => setForm({ ...form, keyword: e.target.value })}
              />
            </div>
          )}

          {/* 通道开关 */}
          <div className="col-span-2 rounded-lg border border-border bg-muted/20 p-3">
            <div className="mb-2 text-xs font-medium text-muted-foreground">
              本方案启用的通知渠道（默认使用右上角「推送配置中心」的全局参数）
            </div>
            <div className="grid grid-cols-2 gap-2.5 text-sm">
              <label className="flex items-center justify-between rounded-md border border-border bg-background/60 px-3 py-1.5">
                <span>📱 Bark 推送</span>
                <Switch
                  checked={Boolean(form.bark_enabled)}
                  onCheckedChange={(v) => setForm({ ...form, bark_enabled: v })}
                />
              </label>
              <label className="flex items-center justify-between rounded-md border border-border bg-background/60 px-3 py-1.5">
                <span>🐦 飞书推送</span>
                <Switch
                  checked={Boolean(form.feishu_enabled)}
                  onCheckedChange={(v) => setForm({ ...form, feishu_enabled: v })}
                />
              </label>
              <label className="flex items-center justify-between rounded-md border border-border bg-background/60 px-3 py-1.5">
                <span>📢 公众号推送</span>
                <Switch
                  checked={Boolean(form.mp_enabled)}
                  onCheckedChange={(v) => {
                    setForm({ ...form, mp_enabled: v, wxpusher_enabled: v });
                  }}
                />
              </label>
              <label className="flex items-center justify-between rounded-md border border-border bg-background/60 px-3 py-1.5">
                <span>🧩 小程序 / Webhook</span>
                <Switch
                  checked={Boolean(form.mini_enabled)}
                  onCheckedChange={(v) => setForm({ ...form, mini_enabled: v })}
                />
              </label>
              <label className="col-span-2 flex items-center justify-between rounded-md border border-border bg-background/60 px-3 py-1.5">
                <span>🔧 方案级单独分群 / 覆盖（Bark / 飞书分群 / 钉钉）</span>
                <Switch
                  checked={showCustomOverride}
                  onCheckedChange={setShowCustomOverride}
                />
              </label>
            </div>

            {showCustomOverride && (
              <div className="mt-3 grid gap-2 border-t border-border pt-3">
                <Input
                  value={form.feishu_chat_id || ""}
                  onChange={(e) => setForm({ ...form, feishu_chat_id: e.target.value })}
                  placeholder="本方案专属飞书接收群 Chat ID（oc_...，多方案分群用，留空走全局）"
                />
                <Input
                  value={form.feishu_webhook || ""}
                  onChange={(e) => setForm({ ...form, feishu_webhook: e.target.value })}
                  placeholder="本方案专属飞书群机器人 Webhook（留空走全局）"
                />
                <Input
                  value={form.bark_url || ""}
                  onChange={(e) => setForm({ ...form, bark_url: e.target.value })}
                  placeholder="本方案专属 Bark Key/URL（留空则走全局）"
                />
                <Input
                  value={form.dingtalk_webhook || ""}
                  onChange={(e) => setForm({ ...form, dingtalk_webhook: e.target.value })}
                  placeholder="本方案专属钉钉 Webhook URL（留空则走全局）"
                />
                <Input
                  value={form.dingtalk_secret || ""}
                  onChange={(e) => setForm({ ...form, dingtalk_secret: e.target.value })}
                  placeholder="本方案专属钉钉加签密钥 SEC...（可选）"
                />
              </div>
            )}
          </div>

          <DialogFooter className="col-span-2 mt-1">
            <Button type="button" variant="outline" onClick={onClose}>取消</Button>
            <Button type="submit">保存</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
