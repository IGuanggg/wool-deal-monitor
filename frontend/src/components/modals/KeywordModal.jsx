import React, { useState } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/helpers/api";
import { useMutation } from "@tanstack/react-query";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "@/components/ui/select";

const DEFAULT_KEYWORD = {
  keyword: "",
  source_scope: "all",
  order_type: "time",
  price_min: 0,
  price_max: 999999,
  must_contain: "",
  exclude_words: "",
  allow_unknown_price: true,
  category_id: "",
  brand_id: "",
  mall_id: "",
};

export default function KeywordModal({ mode, initial, onSubmit, onClose }) {
  const [form, setForm] = useState({
    ...DEFAULT_KEYWORD,
    ...(initial || {}),
    allow_unknown_price:
      initial?.allow_unknown_price === undefined ? true : Boolean(initial.allow_unknown_price),
  });
  const [sample, setSample] = useState("");
  const preview = useMutation({
    mutationFn: (payload) => apiRequest("/api/keywords/preview", {
      method: "POST", body: JSON.stringify(payload),
    }).then((response) => response.data),
  });
  const currentPreview = preview.variables?.rule === form && preview.variables?.title === sample;
  const title = mode === "edit" ? "编辑监控关键词与过滤规则" : "添加监控关键词";

  function submitForm(event) {
    event.preventDefault();
    onSubmit({
      ...form,
      keyword: String(form.keyword || "").trim(),
      must_contain: String(form.must_contain || "").trim(),
      exclude_words: String(form.exclude_words || "").trim(),
      allow_unknown_price: Boolean(form.allow_unknown_price),
    });
  }

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <form onSubmit={submitForm} className="grid grid-cols-2 gap-3.5">
          <div className="col-span-2 grid gap-1.5">
            <Label>搜索关键词</Label>
            <Input
              required
              pattern=".*\S.*"
              placeholder="例如: 纸尿裤 试用 / 特仑苏 纯牛奶"
              value={form.keyword}
              onChange={(e) => setForm({ ...form, keyword: e.target.value })}
            />
          </div>

          <div className="grid gap-1.5">
            <Label>数据源范围</Label>
            <Select
              value={form.source_scope || "all"}
              onValueChange={(v) => setForm({ ...form, source_scope: v })}
            >
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">三源聚合（值得买 + 线报酷 + 线报屋）</SelectItem>
                <SelectItem value="smzdm">仅什么值得买</SelectItem>
                <SelectItem value="xianbao">仅线报酷 / RSS 聚合</SelectItem>
                <SelectItem value="hxm5">仅线报屋推送</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="grid gap-1.5">
            <Label>排序方式（值得买）</Label>
            <Select value={form.order_type || "time"} onValueChange={(v) => setForm({ ...form, order_type: v })}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="time">按最新发布时间</SelectItem>
                <SelectItem value="price_asc">价格从低到高</SelectItem>
                <SelectItem value="price_desc">价格从高到低</SelectItem>
                <SelectItem value="rating">按值友评分</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="grid gap-1.5">
            <Label>最低价格（元，支持小数）</Label>
            <Input
              type="number"
              min="0"
              step="0.01"
              value={form.price_min ?? 0}
              onChange={(e) => setForm({ ...form, price_min: Number(e.target.value) })}
            />
          </div>

          <div className="grid gap-1.5">
            <Label>最高价格（元，如 9.9）</Label>
            <Input
              type="number"
              min="0"
              step="0.01"
              value={form.price_max >= 999999 ? "" : form.price_max}
              placeholder="不限"
              onChange={(e) => setForm({ ...form, price_max: e.target.value ? Number(e.target.value) : 999999 })}
            />
          </div>

          <div className="col-span-2 grid gap-1.5">
            <Label>必含特征词（选填，用 | 分隔表示命中任一即可）</Label>
            <Input
              value={form.must_contain || ""}
              placeholder="例如: 试用|体验|U先|小样|派样"
              onChange={(e) => setForm({ ...form, must_contain: e.target.value })}
            />
          </div>

          <div className="col-span-2 grid gap-1.5">
            <Label>排除黑名单词（选填，用 | 分隔，命中即丢弃）</Label>
            <Input
              value={form.exclude_words || ""}
              placeholder="例如: 成人|宠物|整箱|囤货|临期|二手"
              onChange={(e) => setForm({ ...form, exclude_words: e.target.value })}
            />
          </div>

          <div className="col-span-2 flex items-center justify-between rounded-md border border-border bg-muted/20 px-3 py-2">
            <div>
              <span className="text-sm font-medium">放行未标明数字金额的线报</span>
              <p className="text-xs text-muted-foreground">部分免费入会礼标题不含数字，开启后只要通过关键词过滤即放行；盯正装低价建议关闭。</p>
            </div>
            <Switch
              checked={Boolean(form.allow_unknown_price)}
              onCheckedChange={(v) => setForm({ ...form, allow_unknown_price: v })}
            />
          </div>

          <section className="col-span-2 grid gap-2 rounded-lg border border-primary/25 bg-primary/5 p-3">
            <Label htmlFor="rule-sample">标题试跑</Label>
            <div className="flex gap-2">
              <Input id="rule-sample" placeholder="粘贴一条商品标题" value={sample}
                onChange={(event) => setSample(event.target.value)} />
              <Button type="button" variant="secondary" disabled={!sample.trim() || preview.isPending}
                onClick={() => preview.mutate({ title: sample, rule: form })}>试跑标题</Button>
            </div>
            <p aria-live="polite" className={currentPreview && preview.data ? (preview.data.accepted ? "text-xs text-emerald-500" : "text-xs text-amber-500") : "text-xs text-muted-foreground"}>
              {currentPreview && preview.data
                ? (preview.data.reason + " · " + (preview.data.price == null ? "价格未知" : "识别价 ¥" + preview.data.price.toFixed(2)))
                : currentPreview && preview.error ? preview.error.message : "使用当前词组与价格条件试算，无需保存。"}
            </p>
          </section>
          <DialogFooter className="col-span-2 mt-1">
            <Button type="button" variant="outline" onClick={onClose}>取消</Button>
            <Button type="submit">保存</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
