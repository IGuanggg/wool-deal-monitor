import React, { useState, useEffect } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useGlobalSettings, useUpdateSettings } from "@/helpers/api";
import { toast } from "sonner";

export default function SettingsModal({ onClose }) {
  const { data: settings } = useGlobalSettings();
  const updateSettingsMut = useUpdateSettings();

  const [form, setForm] = useState({
    xianbao_enabled: true,
    xianbao_base_url: "https://new.xianbao.fun",
    custom_rss_urls: "",
    image_server_host: "127.0.0.1",
    image_server_port: 18080,
  });

  useEffect(() => {
    if (!settings) return;
    const rawEnabled = settings.xianbao_enabled?.value;
    setForm({
      xianbao_enabled:
        rawEnabled === undefined ? true : !["false", "0", "off"].includes(String(rawEnabled).toLowerCase()),
      xianbao_base_url: settings.xianbao_base_url?.value || "https://new.xianbao.fun",
      custom_rss_urls: settings.custom_rss_urls?.value || "",
      image_server_host: settings.image_server_host?.value || "127.0.0.1",
      image_server_port: Number(settings.image_server_port?.value || 18080),
    });
  }, [settings]);

  async function handleSubmit(event) {
    event.preventDefault();
    try {
      await updateSettingsMut.mutateAsync(form);
      onClose();
      toast.success("数据源与系统配置已保存");
    } catch (e) {
      toast.error(`保存失败：${e.message}`);
    }
  }

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>数据源与系统设置</DialogTitle>
          <DialogDescription>
            管理多源聚合抓取（什么值得买 + 线报酷开放 API + 线报屋推送 + 自定义 RSSHub 源）及钉钉卡片公网图片服务。
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex items-center justify-between rounded-lg border border-border bg-muted/20 p-3">
            <div>
              <strong className="text-sm">启用「线报酷开放 API」聚合源</strong>
              <p className="text-xs text-muted-foreground">无需注册密钥，实时补充微博/赚客吧/豆瓣羊毛组等 1 元 U先试用车。</p>
            </div>
            <Switch
              checked={form.xianbao_enabled}
              onCheckedChange={(v) => setForm({ ...form, xianbao_enabled: v })}
            />
          </div>

          {form.xianbao_enabled && (
            <div className="grid gap-1.5">
              <Label>线报酷 API 域名</Label>
              <Input
                value={form.xianbao_base_url}
                onChange={(e) => setForm({ ...form, xianbao_base_url: e.target.value })}
                placeholder="https://new.xianbao.fun"
              />
            </div>
          )}

          <div className="grid gap-1.5">
            <Label>自定义 RSS / Atom 订阅源（可选，每行一个 URL，支持自建 RSSHub）</Label>
            <textarea
              rows={3}
              value={form.custom_rss_urls}
              onChange={(e) => setForm({ ...form, custom_rss_urls: e.target.value })}
              placeholder={"https://rsshub.app/smzdm/baicai\nhttp://rsshub:1200/smzdm/keyword/试用"}
              className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>

          <div className="grid grid-cols-2 gap-3 border-t border-border pt-3">
            <div className="grid gap-1.5">
              <Label>公网图片服务地址（钉钉附图可选）</Label>
              <Input
                value={form.image_server_host}
                onChange={(e) => setForm({ ...form, image_server_host: e.target.value })}
              />
            </div>
            <div className="grid gap-1.5">
              <Label>公网图片服务端口</Label>
              <Input
                type="number"
                min="1"
                max="65535"
                value={form.image_server_port}
                onChange={(e) => setForm({ ...form, image_server_port: Number(e.target.value) })}
              />
            </div>
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>取消</Button>
            <Button type="submit" disabled={updateSettingsMut.isPending}>保存设置</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
