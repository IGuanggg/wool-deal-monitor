import React, { useState, useMemo, useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Activity, AlertCircle, ArrowUpRight, Bell, Blocks, CheckCircle2,
  CircleDollarSign, Clock3, Copy, Layers, Link2, ListChecks, Lock,
  MessageSquare, Moon, PackageOpen, Play, Plus, Radar, Radio,
  RefreshCw, Search, Send, Settings, ShieldCheck, SlidersHorizontal,
  Smartphone, Sun, Trash2, Wand2, Zap,
} from "lucide-react";

import {
  useAuthCheck, clearStoredToken,
  useSchemes, useMonitorStatus, useSystemInfo, useSchemeDetail,
  useCreateScheme, useUpdateScheme, useDeleteScheme, useScanSchemeNow,
  useAddKeyword, useUpdateKeyword, useDeleteKeyword, useRestartScheme,
  useGlobalSettings, useConvertProductRebate,
} from "@/helpers/api";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip, TooltipContent, TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  SidebarProvider, Sidebar, SidebarHeader, SidebarContent,
  SidebarFooter, SidebarGroup, SidebarGroupLabel, SidebarGroupAction, SidebarGroupContent,
  SidebarMenu, SidebarMenuItem, SidebarMenuButton, SidebarMenuAction,
  SidebarMenuBadge, SidebarInset, SidebarTrigger,
} from "@/components/ui/sidebar";
import LockScreen from "@/components/LockScreen";
import SchemeModal from "@/components/modals/SchemeModal";
import KeywordModal from "@/components/modals/KeywordModal";
import SettingsModal from "@/components/modals/SettingsModal";
import PresetLibraryModal from "@/components/modals/PresetLibraryModal";
import NotifyCenterModal from "@/components/modals/NotifyCenterModal";
import BackupSecurityModal from "@/components/modals/BackupSecurityModal";
import RebateModal from "@/components/modals/RebateModal";

const SOURCE_LABELS = {
  smzdm: "值得买",
  xianbao: "线报酷",
  hxm5: "线报屋",
  rss: "RSS源",
};

const SOURCE_STYLE = {
  smzdm: "border-rose-500/25 bg-rose-500/10 text-rose-500 dark:text-rose-400",
  hxm5: "border-indigo-500/25 bg-indigo-500/10 text-indigo-600 dark:text-indigo-400",
  xianbao: "border-sky-500/25 bg-sky-500/10 text-sky-600 dark:text-sky-400",
  rss: "border-amber-500/25 bg-amber-500/10 text-amber-600 dark:text-amber-400",
};

const SCOPE_LABELS = {
  all: "三源聚合",
  smzdm: "仅值得买",
  xianbao: "线报酷/RSS",
  hxm5: "仅线报屋",
};

const CHANNEL_META = {
  feishu: { icon: Send, label: "飞书", badgeClass: "border-sky-500/30 bg-sky-500/12 text-sky-600 dark:text-sky-400" },
  bark: { icon: Smartphone, label: "Bark", badgeClass: "border-emerald-500/30 bg-emerald-500/12 text-emerald-600 dark:text-emerald-400" },
  dingtalk: { icon: Bell, label: "钉钉", badgeClass: "border-blue-500/30 bg-blue-500/12 text-blue-600 dark:text-blue-400" },
  wxpusher: { icon: MessageSquare, label: "WxPusher", badgeClass: "border-green-500/30 bg-green-500/12 text-green-600 dark:text-green-400" },
  pushplus: { icon: MessageSquare, label: "PushPlus", badgeClass: "border-green-500/30 bg-green-500/12 text-green-600 dark:text-green-400" },
  wechat_mp: { icon: MessageSquare, label: "公众号", badgeClass: "border-emerald-500/30 bg-emerald-500/12 text-emerald-600 dark:text-emerald-400" },
  wx_mini: { icon: Blocks, label: "小程序", badgeClass: "border-violet-500/30 bg-violet-500/12 text-violet-600 dark:text-violet-400" },
  custom_webhook: { icon: Link2, label: "Webhook", badgeClass: "border-amber-500/30 bg-amber-500/12 text-amber-600 dark:text-amber-400" },
  wechat: { icon: MessageSquare, label: "微信", badgeClass: "border-green-500/30 bg-green-500/12 text-green-600 dark:text-green-400" },
};

function isDirectEcommerceUrl(url = "") {
  return /(jd\.com|3\.cn|taobao\.com|tmall\.com|tb\.cn|yangkeduo\.com|pinduoduo\.com|vip\.com)/i.test(String(url));
}

function moneyRange(keyword) {
  if (!keyword) return "不限";
  const minVal = Number(keyword.price_min || 0);
  const maxVal = keyword.price_max === undefined || keyword.price_max === null ? 999999 : Number(keyword.price_max);
  if (minVal <= 0 && maxVal >= 999999) return "不限价格";
  if (minVal <= 0 && maxVal === 0) return "仅 0 元免费";
  if (minVal <= 0) return `≤ ¥${maxVal}`;
  if (maxVal >= 999999) return `≥ ¥${minVal}`;
  return `¥${minVal} ~ ¥${maxVal}`;
}

function stripTags(value = "") {
  return String(value).replace(/<[^>]+>/g, "").trim();
}

function isTrue(val, def = false) {
  if (val === undefined || val === null || val === "") return def;
  return ["true", "1", "yes", "on"].includes(String(val).toLowerCase());
}

function formatShortTime(ts = "") {
  const s = String(ts || "").trim();
  if (!s) return "";
  if (s.length >= 16) return s.slice(5, 16);
  return s;
}

/* ---------- AppSidebar ---------- */
function AppSidebar({ schemes, status, selectedId, onSelect, onToggle, onNewScheme, onOpenPresets, onOpenRebate, onOpenBackup }) {
  return (
    <Sidebar collapsible="icon" variant="inset">
      <SidebarHeader className="gap-3 pt-3">
        <div className="flex items-center gap-2.5 px-2 py-1 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary via-blue-500 to-emerald-500 text-white shadow-[0_6px_18px_-4px_rgba(59,130,246,0.55)] ring-1 ring-white/20 group-data-[collapsible=icon]:size-7">
            <Radar size={16} className="group-data-[collapsible=icon]:size-4" />
          </div>
          <div className="flex flex-col overflow-hidden group-data-[collapsible=icon]:hidden">
            <strong className="truncate text-sm font-semibold tracking-tight">好价 & 羊毛雷达</strong>
            <span className="truncate text-[11px] text-muted-foreground">多源实时线报控制台</span>
          </div>
        </div>
        <div className="flex flex-col gap-1.5 px-2 group-data-[collapsible=icon]:hidden">
          <Button variant="secondary" size="sm" className="h-8 w-full justify-start gap-2 rounded-lg text-xs font-medium" onClick={onOpenPresets}>
            <Layers size={13} className="text-primary" /> 内置多品类模板库
          </Button>
          <Button variant="outline" size="sm" className="h-8 w-full justify-start gap-2 rounded-lg text-xs font-medium" onClick={onOpenRebate}>
            <Wand2 size={13} className="text-amber-500" /> 自购返利 & 在线洗链
          </Button>
          <Button variant="outline" size="sm" className="h-8 w-full justify-start gap-2 rounded-lg text-xs font-medium" onClick={onOpenBackup}>
            <ShieldCheck size={13} className="text-emerald-500" /> 备份防丢 & 密码设置
          </Button>
        </div>
      </SidebarHeader>

      <SidebarContent className="pt-1">
        <SidebarGroup>
          <SidebarGroupLabel className="text-[11px] uppercase tracking-wider text-muted-foreground/80">
            <span className="flex items-center gap-1.5">
              <Search size={12} />
              {schemes.length ? `监控方案 (${schemes.length})` : "暂无方案"}
            </span>
          </SidebarGroupLabel>
          <SidebarGroupAction onClick={onNewScheme} title="新建方案">
            <Plus size={15} />
            <span className="sr-only">新建方案</span>
          </SidebarGroupAction>
          <SidebarGroupContent>
            <SidebarMenu className="gap-1">
              {schemes.map((scheme) => {
                const runtimeScheme = status.schemes?.find((item) => item.id === scheme.id);
                const isRunning = runtimeScheme?.is_running;
                const active = selectedId === scheme.id;
                return (
                  <SidebarMenuItem key={scheme.id}>
                    <SidebarMenuButton
                      isActive={active}
                      onClick={() => onSelect(scheme.id)}
                      tooltip={scheme.name}
                      className={`relative h-12 rounded-xl transition-all ${
                        active ? "bg-primary/10 text-foreground ring-1 ring-primary/25" : "hover:bg-accent/70"
                      }`}
                    >
                      <span className={`flex size-2 shrink-0 rounded-full ${
                        isRunning
                          ? "bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,0.22)]"
                          : scheme.is_active
                            ? "bg-amber-500"
                            : "bg-muted-foreground/35"
                      }`} />
                      <span className="flex flex-1 flex-col overflow-hidden">
                        <span className="truncate text-[13px] font-medium">{scheme.name}</span>
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          {isRunning ? "监控中" : scheme.is_active ? "已启用" : "已停用"} · {scheme.refresh_interval}s
                        </span>
                      </span>
                    </SidebarMenuButton>
                    <SidebarMenuAction
                      onClick={(e) => { e.stopPropagation(); onToggle(scheme); }}
                      showOnHover
                      title={scheme.is_active ? "停用" : "启用"}
                    >
                      <Switch
                        checked={Boolean(scheme.is_active)}
                        className="scale-75"
                        onCheckedChange={() => onToggle(scheme)}
                      />
                    </SidebarMenuAction>
                    {runtimeScheme?.notification_stats?.success > 0 && (
                      <SidebarMenuBadge className="rounded-full bg-emerald-500/15 px-1.5 text-[10px] font-semibold text-emerald-500">
                        {runtimeScheme.notification_stats.success}
                      </SidebarMenuBadge>
                    )}
                  </SidebarMenuItem>
                );
              })}
              {!schemes.length && (
                <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border/70 p-5 text-center text-muted-foreground">
                  <PackageOpen size={22} className="opacity-60" />
                  <span className="text-xs">从模板库导入或新建方案</span>
                </div>
              )}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter className="pb-2">
        <div className="flex items-center justify-between gap-2 rounded-xl border border-border/60 bg-muted/35 px-2.5 py-2 text-[11px] text-muted-foreground group-data-[collapsible=icon]:hidden">
          <span className="flex items-center gap-1.5">
            <span className={`size-1.5 rounded-full ${status.running ? "bg-emerald-500 animate-pulse" : "bg-muted-foreground/45"}`} />
            {status.running_tasks ? `${status.running_tasks} 任务运行中` : "引擎待机"}
          </span>
          <span className="flex items-center gap-1 font-medium text-foreground/75">
            <Radio size={11} className="text-primary" />
            多源聚合
          </span>
        </div>
      </SidebarFooter>
    </Sidebar>
  );
}

/* ---------- MetricCard ---------- */
function MetricCard({ label, value, sublabel, icon: Icon, tint, onClick }) {
  return (
    <Card
      onClick={onClick}
      className={`group relative overflow-hidden border-border/75 bg-card/85 transition-all duration-200 ${
        onClick ? "cursor-pointer hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md" : ""
      }`}
    >
      <div className={`pointer-events-none absolute -right-6 -top-6 size-20 rounded-full blur-2xl opacity-60 transition-opacity group-hover:opacity-100 ${tint.glow}`} />
      <CardContent className="relative flex items-center justify-between gap-3 p-4">
        <div className="flex flex-col gap-0.5">
          <span className="text-xs font-medium text-muted-foreground">{label}</span>
          <strong className="text-2xl font-bold tracking-tight tabular-nums">{value}</strong>
          {sublabel && <span className="text-[11px] text-muted-foreground/80">{sublabel}</span>}
        </div>
        <div className={`flex size-10 shrink-0 items-center justify-center rounded-xl border ${tint.box}`}>
          <Icon size={18} />
        </div>
      </CardContent>
    </Card>
  );
}

/* ---------- SourceHealthStrip ---------- */
function SourceHealthStrip({ sourceHealth = [] }) {
  if (!sourceHealth.length) return null;

  return (
    <div className="mt-4 border-t border-border/60 pt-3.5">
      <div className="mb-2 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span className="flex items-center gap-1.5 font-medium text-foreground/80">
          <Radio size={12} className="text-primary" />
          各数据源抓取状态
        </span>
        <span>区分有数据 / 空结果 / 抓取失败 / 从未成功</span>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {sourceHealth.map((item) => {
          const label = SOURCE_LABELS[item.source] || item.source;
          const status = item.last_status || "never";
          const lastOkTime = formatShortTime(item.last_success_at);
          const fails = Number(item.consecutive_failures || 0);

          let dotClass = "bg-muted-foreground/40";
          let boxClass = "border-border/65 bg-background/55";
          let statusText = "尚未巡检";
          let subText = "等待首轮建立基线";

          if (status === "ok") {
            dotClass = "bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,0.18)]";
            boxClass = "border-emerald-500/20 bg-emerald-500/[0.04]";
            statusText = `正常 · ${item.last_item_count} 条`;
            subText = lastOkTime ? `最近成功 ${lastOkTime}` : "刚刚成功";
          } else if (status === "empty") {
            dotClass = "bg-sky-400";
            boxClass = "border-sky-500/20 bg-sky-500/[0.04]";
            statusText = "空结果 (正常)";
            subText = lastOkTime ? `最近成功 ${lastOkTime}` : "本次无新条目";
          } else if (status === "error") {
            dotClass = "bg-rose-500 animate-pulse";
            boxClass = "border-rose-500/30 bg-rose-500/[0.06]";
            statusText = `连续失败 ${fails} 次`;
            subText = lastOkTime ? `上次成功 ${lastOkTime}` : "从未成功";
          }

          const card = (
            <div
              className={`flex items-center justify-between gap-2.5 rounded-xl border px-3 py-2 transition-colors ${boxClass}`}
            >
              <div className="flex min-w-0 items-center gap-2">
                <span className={`size-2 shrink-0 rounded-full ${dotClass}`} />
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="text-xs font-semibold text-foreground">{label}</span>
                    <span className={`truncate text-[11px] font-medium ${
                      status === "error"
                        ? "text-rose-500 dark:text-rose-400"
                        : status === "ok"
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-muted-foreground"
                    }`}>
                      {statusText}
                    </span>
                  </div>
                  <div className="truncate text-[10px] text-muted-foreground tabular-nums">
                    {subText}
                  </div>
                </div>
              </div>
              {status === "error" && (
                <AlertCircle size={14} className="shrink-0 text-rose-500" />
              )}
            </div>
          );

          if (status === "error" && item.last_error) {
            return (
              <Tooltip key={item.source}>
                <TooltipTrigger asChild>{card}</TooltipTrigger>
                <TooltipContent className="max-w-xs break-all text-xs">
                  {label} 最近报错：{item.last_error}
                </TooltipContent>
              </Tooltip>
            );
          }
          return <React.Fragment key={item.source}>{card}</React.Fragment>;
        })}
      </div>
    </div>
  );
}

/* ---------- ProductRow ---------- */
function ProductRow({ product, onConvertRebate, converting }) {
  const srcKey = product.source || "smzdm";
  const srcLabel = SOURCE_LABELS[srcKey] || "值得买";
  const srcChip = SOURCE_STYLE[srcKey] || "border-border bg-muted text-muted-foreground";
  const hasRebate = Boolean(product.rebate_converted);
  const { rebate_url: rebateUrl, rebate_tpwd: password, source_article_url: sourceUrl } = product;
  const isXianbaoDirect = !hasRebate && ["hxm5", "xianbao", "rss"].includes(srcKey) && isDirectEcommerceUrl(product.article_url);
  const cleanPrice = stripTags(product.article_price || "见详情");
  const isFree = cleanPrice.includes("免费") || cleanPrice === "¥0" || cleanPrice === "0元";

  return (
    <div className="group/prod flex items-center justify-between gap-3 rounded-xl border border-border/70 bg-background/55 p-3 transition-all duration-150 hover:border-primary/35 hover:bg-accent/40 hover:shadow-xs">
      <a
        href={product.article_url || "#"}
        target="_blank"
        rel="noreferrer"
        className="min-w-0 flex-1 no-underline"
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`inline-flex shrink-0 items-center rounded-md border px-1.5 py-0.5 text-[10px] font-medium leading-none ${srcChip}`}>
            {srcLabel}
          </span>
          {hasRebate && (
            <Badge variant={rebateUrl ? "success" : password ? "warning" : "secondary"} className="px-1.5 py-0 text-[10px]">
              {rebateUrl ? "返利链接" : password ? "返利口令" : "历史转链"}
            </Badge>
          )}
          {isXianbaoDirect && (
            <Badge variant="default" className="px-1.5 py-0 text-[10px]">
              直达商品
            </Badge>
          )}
          <strong className="min-w-0 flex-1 truncate text-[13px] font-medium text-foreground transition-colors group-hover/prod:text-primary">
            {product.article_title}
          </strong>
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
          <span>命中 <span className="text-foreground/75">{product.keyword}</span></span>
          <span>·</span>
          <span className="truncate">{product.article_mall || "精选渠道"}</span>
          {product.article_date && (
            <>
              <span>·</span>
              <span className="tabular-nums">{product.article_date}</span>
            </>
          )}
        </div>
      </a>

      <div className="flex shrink-0 items-center gap-1.5">
        {password && (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            className="h-7 gap-1 rounded-lg px-2 text-[11px]"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(password);
                toast.success("淘口令已复制");
              } catch {
                window.prompt("请复制淘口令", password);
              }
            }}
          >
            <Copy size={11} /> 口令
          </Button>
        )}
        {sourceUrl && sourceUrl !== product.article_url && (
          <a
            href={sourceUrl}
            target="_blank"
            rel="noreferrer"
            className="rounded-md px-1.5 py-1 text-[11px] text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
          >
            原线报
          </a>
        )}
        {!hasRebate && onConvertRebate && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={converting}
            className="h-7 rounded-lg px-2 text-[11px] text-amber-600 dark:text-amber-400 opacity-80 hover:opacity-100"
            title="剥离原推广尾巴并转为我的返利链接"
            onClick={(e) => {
              e.preventDefault();
              onConvertRebate(product.id);
            }}
          >
            转返利
          </Button>
        )}
        <a
          href={product.article_url || "#"}
          target="_blank"
          rel="noreferrer"
          className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-semibold tabular-nums no-underline transition-colors ${
            isFree
              ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
              : "border-rose-500/20 bg-rose-500/10 text-rose-500 dark:text-rose-400"
          }`}
        >
          <span>{cleanPrice}</span>
          {product.article_url && (
            <ArrowUpRight size={13} className="opacity-70 transition-transform group-hover/prod:-translate-y-0.5 group-hover/prod:translate-x-0.5 group-hover/prod:opacity-100" />
          )}
        </a>
      </div>
    </div>
  );
}

/* ---------- KeywordRow ---------- */
function KeywordRow({ keyword, onEdit, onDelete }) {
  const scopeLabel = SCOPE_LABELS[keyword.source_scope || "all"] || "三源聚合";
  return (
    <div className="group/kw flex items-center justify-between gap-3 rounded-xl border border-border/70 bg-background/55 p-3 transition-all duration-150 hover:border-border hover:bg-accent/40">
      <div className="min-w-0 flex-1 space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <strong className="truncate text-[13px] font-semibold">{keyword.keyword}</strong>
          <Badge variant="secondary" className="px-1.5 py-0 text-[10px] font-normal">
            {scopeLabel}
          </Badge>
          <span className="inline-flex items-center rounded-md border border-rose-500/20 bg-rose-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-rose-500 dark:text-rose-400 tabular-nums">
            {moneyRange(keyword)}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {keyword.must_contain && (
            <span className="inline-flex max-w-full items-center gap-1 truncate rounded-md border border-emerald-500/20 bg-emerald-500/8 px-1.5 py-0.5 text-emerald-600 dark:text-emerald-400">
              <span className="font-medium opacity-75">必含</span>
              <span className="truncate">{keyword.must_contain}</span>
            </span>
          )}
          {keyword.exclude_words && (
            <span className="inline-flex max-w-full items-center gap-1 truncate rounded-md border border-rose-500/20 bg-rose-500/8 px-1.5 py-0.5 text-rose-600 dark:text-rose-400">
              <span className="font-medium opacity-75">排除</span>
              <span className="truncate">{keyword.exclude_words}</span>
            </span>
          )}
          {!keyword.must_contain && !keyword.exclude_words && (
            <span className="text-muted-foreground">无附加词组限制</span>
          )}
        </div>
      </div>
      <div className="flex shrink-0 gap-1 opacity-75 transition-opacity group-hover/kw:opacity-100">
        <Button variant="ghost" size="sm" className="h-7 rounded-lg px-2.5 text-xs" onClick={() => onEdit(keyword)}>
          编辑
        </Button>
        <Button variant="ghost" size="sm" className="h-7 rounded-lg px-2.5 text-xs text-rose-500 hover:bg-rose-500/10 hover:text-rose-500" onClick={() => onDelete(keyword.id)}>
          删除
        </Button>
      </div>
    </div>
  );
}

/* ---------- DetailView ---------- */
function DetailView({
  detail,
  selectedRuntime,
  channelSummary,
  scanning,
  convertingProduct,
  onEdit,
  onToggle,
  onScanNow,
  onRestart,
  onDelete,
  onAddKeyword,
  onEditKeyword,
  onDeleteKeyword,
  onConvertProductRebate,
  onOpenNotifyTab,
}) {
  const [sourceFilter, setSourceFilter] = useState("all");
  const products = detail.recent_products || [];
  const sources = [...new Set(products.map((p) => p.source || "smzdm"))];
  // 切换方案或当前来源不存在时自动回退到“全部”，避免残留空列表
  const activeSourceFilter = sourceFilter === "all" || sources.includes(sourceFilter) ? sourceFilter : "all";
  const visibleProducts = products.filter((p) => activeSourceFilter === "all" || (p.source || "smzdm") === activeSourceFilter);
  const sourceCounts = useMemo(() => {
    const counts = { all: products.length };
    for (const p of products) {
      const k = p.source || "smzdm";
      counts[k] = (counts[k] || 0) + 1;
    }
    return counts;
  }, [products]);

  useEffect(() => {
    setSourceFilter("all");
  }, [detail.id]);

  return (
    <div className="flex flex-col gap-4">
      {/* Scheme Command Banner + Per-Source Crawl Health */}
      <Card className="relative overflow-hidden border-border/80 bg-gradient-to-br from-primary/[0.08] via-card/95 to-emerald-500/[0.05]">
        <div className="pointer-events-none absolute -right-12 -top-12 size-44 rounded-full bg-primary/10 blur-3xl" />
        <CardContent className="relative p-5 sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={selectedRuntime?.is_running ? "success" : detail.is_active ? "warning" : "secondary"} className="gap-1.5">
                  <span className={`size-1.5 rounded-full ${
                    selectedRuntime?.is_running ? "bg-emerald-500 animate-pulse" : detail.is_active ? "bg-amber-500" : "bg-muted-foreground"
                  }`} />
                  {selectedRuntime?.is_running ? "实时监控中" : detail.is_active ? "已启用" : "已停用"}
                </Badge>
                {selectedRuntime?.is_running && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/20 bg-emerald-500/8 px-2 py-0.5 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
                    <Zap size={11} /> 多源轮询正常
                  </span>
                )}
                {detail.feishu_chat_id && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-sky-500/25 bg-sky-500/10 px-2 py-0.5 text-[11px] font-medium text-sky-600 dark:text-sky-400">
                    <Send size={10} /> 独立飞书群
                  </span>
                )}
              </div>

              <h2 className="truncate text-xl font-bold tracking-tight sm:text-2xl">{detail.name}</h2>
              {detail.description && (
                <p className="max-w-2xl text-xs leading-relaxed text-muted-foreground">{detail.description}</p>
              )}

              <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1 rounded-md border border-border/60 bg-background/60 px-2 py-0.5 tabular-nums">
                  <SlidersHorizontal size={11} className="text-primary" />
                  {detail.keywords?.length || 0} 条规则
                </span>
                <span className="inline-flex items-center gap-1 rounded-md border border-border/60 bg-background/60 px-2 py-0.5 tabular-nums">
                  <Clock3 size={11} className="text-primary" />
                  每 {detail.refresh_interval}s 巡检
                </span>
                <span className="inline-flex items-center gap-1 rounded-md border border-border/60 bg-background/60 px-2 py-0.5 tabular-nums">
                  <CheckCircle2 size={11} className="text-emerald-500" />
                  今日送达 {detail.notification_stats?.success || 0} 条
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button onClick={() => onScanNow(detail.id)} disabled={scanning} className="shadow-sm">
                <Play size={14} /> {scanning ? "巡检中..." : "立即巡检"}
              </Button>
              <Button
                variant={detail.is_active ? "secondary" : "outline"}
                onClick={() => onToggle(detail)}
              >
                {detail.is_active ? "停用方案" : "启用方案"}
              </Button>
              <Button variant="outline" onClick={() => onEdit(detail)}>编辑</Button>
              <Button variant="outline" onClick={() => onRestart(detail.id)}>
                <RefreshCw size={14} /> 重启
              </Button>
              <Button
                variant="outline"
                className="border-rose-500/25 text-rose-500 hover:bg-rose-500/10 hover:text-rose-500"
                onClick={() => onDelete(detail.id)}
              >
                <Trash2 size={14} /> 删除
              </Button>
            </div>
          </div>

          <SourceHealthStrip sourceHealth={detail.source_health || []} />
        </CardContent>
      </Card>

      {/* Main Split Panels: Rules & Deals */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="flex flex-col">
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
            <div>
              <CardTitle className="text-[15px]">监控关键词与过滤规则</CardTitle>
              <CardDescription>支持价格区间、必含特征词、排除黑名单与实时标题试跑</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={onAddKeyword}>
              <Plus size={14} /> 添加关键词
            </Button>
          </CardHeader>
          <CardContent className="flex max-h-[440px] flex-1 flex-col gap-2 overflow-auto pt-0">
            {(detail.keywords || []).map((kw) => (
              <KeywordRow key={kw.id} keyword={kw} onEdit={onEditKeyword} onDelete={onDeleteKeyword} />
            ))}
            {!detail.keywords?.length && (
              <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border/70 p-10 text-center text-muted-foreground">
                <PackageOpen size={24} className="opacity-60" />
                <span className="text-xs">还没有关键词，点击右上角添加第一条规则</span>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-[15px]">最近抓到的好价 / 线报</CardTitle>
                <CardDescription>线报源自动剥壳直达或走个人返利，点击直达领券</CardDescription>
              </div>
              {products.length > 0 && (
                <div className="inline-flex flex-wrap items-center gap-1 rounded-lg border border-border/70 bg-muted/40 p-0.5" aria-label="筛选线报来源">
                  {["all", ...sources].map((source) => {
                    const selected = activeSourceFilter === source;
                    return (
                      <button
                        key={source}
                        type="button"
                        aria-pressed={selected}
                        onClick={() => setSourceFilter(source)}
                        className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-all ${
                          selected
                            ? "bg-card text-foreground shadow-xs"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        <span>{source === "all" ? "全部" : SOURCE_LABELS[source] || source}</span>
                        <span className="text-[10px] opacity-65 tabular-nums">{sourceCounts[source] || 0}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </CardHeader>
          <CardContent className="flex max-h-[440px] flex-1 flex-col gap-2 overflow-auto pt-0">
            {visibleProducts.map((product) => (
              <ProductRow
                key={product.id}
                product={product}
                converting={convertingProduct}
                onConvertRebate={onConvertProductRebate}
              />
            ))}
            {!visibleProducts.length && (
              <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-border/70 p-10 text-center text-muted-foreground">
                <PackageOpen size={24} className="opacity-60" />
                <span className="text-xs">暂无记录，点击上方「立即巡检」马上抓取一轮</span>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Real-time Delivery Channels */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
          <div>
            <CardTitle className="text-[15px]">实时推送通道状态</CardTitle>
            <CardDescription>点击任意通道配置密钥、分群规则或发送即时测试消息</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => onOpenNotifyTab("feishu")}>
            <Bell size={13} /> 推送配置中心
          </Button>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
            {channelSummary.map((ch) => {
              const Icon = ch.icon;
              return (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onOpenNotifyTab(ch.id)}
                  className={`group/ch flex items-center gap-3 rounded-xl border px-3.5 py-3 text-left transition-all duration-150 hover:-translate-y-0.5 ${
                    ch.ready
                      ? "border-emerald-500/25 bg-emerald-500/[0.04] hover:border-emerald-500/45"
                      : "border-border/75 bg-background/50 hover:border-primary/35 hover:bg-accent/50"
                  }`}
                >
                  <div className={`flex size-8 shrink-0 items-center justify-center rounded-lg border ${
                    ch.ready
                      ? "border-emerald-500/25 bg-emerald-500/12 text-emerald-600 dark:text-emerald-400"
                      : "border-border/70 bg-muted/50 text-muted-foreground group-hover/ch:text-foreground"
                  }`}>
                    <Icon size={15} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-xs font-semibold">{ch.label}</span>
                      <span className={`size-1.5 shrink-0 rounded-full ${ch.ready ? "bg-emerald-500" : "bg-muted-foreground/35"}`} />
                    </div>
                    <div className="truncate text-[11px] text-muted-foreground">
                      {ch.hint || (ch.ready ? "已就绪" : "点击配置")}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Recent Delivery Logs */}
      {(detail.notification_logs || []).length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-[15px]">最近通知推送记录</CardTitle>
            <CardDescription>最近 30 条渠道送达与失败重试轨迹（单渠道失败自动退避补发，1 小时内不漏推）</CardDescription>
          </CardHeader>
          <CardContent className="flex max-h-[280px] flex-col gap-1.5 overflow-auto pt-0">
            {(detail.notification_logs || []).map((log) => {
              const meta = CHANNEL_META[log.notification_type] || {
                icon: Bell,
                label: log.notification_type || "未知渠道",
                badgeClass: "border-border bg-muted/40 text-muted-foreground",
              };
              const ChIcon = meta.icon;
              const isOk = log.status === "success";
              const waiting = Boolean(log.awaiting_retry) && !isOk;
              return (
                <div
                  key={log.id}
                  className="flex items-center justify-between gap-2.5 rounded-lg border border-border/65 bg-background/50 px-3 py-2 text-xs transition-colors hover:bg-accent/35"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    <span className={`inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${meta.badgeClass}`}>
                      <ChIcon size={11} />
                      <span>{meta.label}</span>
                    </span>
                    <span className="truncate font-medium text-foreground/90">
                      {log.article_title || `商品 #${log.product_id}`}
                    </span>
                    {!isOk && log.error_message && (
                      <span className="hidden truncate text-[11px] text-rose-500 sm:inline" title={log.error_message}>
                        {log.error_message}
                      </span>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge
                      variant={isOk ? "success" : waiting ? "warning" : log.status === "skipped" ? "secondary" : "destructive"}
                      className="gap-1 px-2 py-0 text-[10px]"
                    >
                      {waiting && <span className="size-1.5 rounded-full bg-amber-500 animate-pulse" />}
                      {isOk ? "已送达" : waiting ? "待重试" : log.status === "skipped" ? "已跳过" : "失败"}
                    </Badge>
                    <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                      {formatShortTime(log.sent_at)}
                    </span>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

/* ---------- WelcomeView ---------- */
function WelcomeView({ onNewScheme, onOpenPresets }) {
  return (
    <Card className="relative overflow-hidden border-dashed border-border/80">
      <CardContent className="flex min-h-[420px] flex-col items-center justify-center gap-6 p-8 text-center">
        <div className="flex size-16 items-center justify-center rounded-2xl bg-gradient-to-br from-primary via-blue-500 to-emerald-500 text-white shadow-[0_14px_34px_-8px_rgba(59,130,246,0.5)]">
          <Radar size={30} />
        </div>
        <div className="max-w-md space-y-2">
          <h2 className="text-xl font-bold tracking-tight">开始监控母婴试用与多品类好价</h2>
          <p className="text-xs leading-relaxed text-muted-foreground">
            聚合「什么值得买 + 线报屋 + 线报酷 + 自定义 RSS」，自动剥壳直达与个人返利转链，秒推飞书、Bark、钉钉、公众号与小程序。
          </p>
        </div>
        <div className="flex flex-wrap justify-center gap-3">
          <Button size="lg" onClick={onOpenPresets}>
            <Layers size={16} /> 从内置品类模板库一键导入
          </Button>
          <Button size="lg" variant="outline" onClick={onNewScheme}>
            <Plus size={16} /> 手动新建方案
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

/* ---------- DetailSkeleton ---------- */
function DetailSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardContent className="p-6">
          <Skeleton className="mb-3 h-6 w-28 rounded-full" />
          <Skeleton className="mb-2 h-8 w-56 rounded-lg" />
          <Skeleton className="h-4 w-72 rounded-md" />
        </CardContent>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {Array.from({ length: 2 }).map((_, i) => (
          <Card key={i}>
            <CardHeader className="pb-3">
              <Skeleton className="h-5 w-28" />
              <Skeleton className="h-3.5 w-44" />
            </CardHeader>
            <CardContent className="flex flex-col gap-2 pt-0">
              {Array.from({ length: 3 }).map((_, j) => (
                <Skeleton key={j} className="h-14 w-full rounded-xl" />
              ))}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}

/* ---------- Main App ---------- */
export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem("theme") || "dark");
  const [selectedId, setSelectedId] = useState(null);
  const [modal, setModal] = useState(null);
  const [forceLocked, setForceLocked] = useState(false);

  const qc = useQueryClient();

  const { data: authData, isLoading: authLoading, refetch: refetchAuth } = useAuthCheck();
  const isAuthed = Boolean(authData?.authenticated) && !forceLocked;
  const usingDefaultPassword = Boolean(authData?.using_default_password);

  const { data: schemes = [] } = useSchemes(isAuthed);
  const { data: status = { running: false, running_tasks: 0, active_schemes: 0, schemes: [] } } = useMonitorStatus(isAuthed);
  const { data: system } = useSystemInfo(isAuthed);
  const { data: detail, isLoading: detailLoading } = useSchemeDetail(selectedId, isAuthed);
  const { data: globalSettings } = useGlobalSettings(isAuthed);

  const createSchemeMut = useCreateScheme();
  const updateSchemeMut = useUpdateScheme();
  const deleteSchemeMut = useDeleteScheme();
  const scanNowMut = useScanSchemeNow();
  const addKeywordMut = useAddKeyword(selectedId);
  const updateKeywordMut = useUpdateKeyword(selectedId);
  const deleteKeywordMut = useDeleteKeyword(selectedId);
  const restartSchemeMut = useRestartScheme();
  const convertProdRebateMut = useConvertProductRebate(selectedId);
  const rebateEnabled = isTrue(globalSettings?.rebate_enabled?.value, false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    localStorage.setItem("theme", theme);
  }, [theme]);

  useEffect(() => {
    function onUnauthorized() {
      setForceLocked(true);
    }
    window.addEventListener("wool:unauthorized", onUnauthorized);
    return () => window.removeEventListener("wool:unauthorized", onUnauthorized);
  }, []);

  useEffect(() => {
    if (isAuthed && !selectedId && schemes.length > 0) {
      setSelectedId(schemes[0].id);
    }
  }, [isAuthed, schemes, selectedId]);

  const channelSummary = useMemo(() => {
    const val = (k) => globalSettings?.[k]?.value || "";
    const barkReady = isTrue(val("bark_enabled") || "true", true) && Boolean(val("bark_url") || detail?.bark_url);
    const feishuSchemeOverride = Boolean(detail?.feishu_chat_id || detail?.feishu_webhook);
    const feishuAppReady = Boolean(val("feishu_app_id") && val("feishu_app_secret") && (detail?.feishu_chat_id || val("feishu_chat_id")));
    const feishuWebhookReady = Boolean(detail?.feishu_webhook || val("feishu_webhook"));
    const feishuReady =
      (isTrue(val("feishu_enabled"), false) || feishuSchemeOverride) &&
      (feishuAppReady || feishuWebhookReady);
    const feishuHint = feishuReady
      ? (detail?.feishu_chat_id ? "方案分群 (应用)" : detail?.feishu_webhook ? "方案专属群" : feishuAppReady ? "应用直发" : "群机器人")
      : "点击配置";
    const dingtalkReady = Boolean(val("dingtalk_webhook") || detail?.dingtalk_webhook);
    const mpReady =
      Boolean(val("wxpusher_app_token") && val("wxpusher_uid")) ||
      (isTrue(val("pushplus_enabled")) && Boolean(val("pushplus_token"))) ||
      (isTrue(val("wechat_mp_enabled")) && Boolean(val("wechat_mp_appid") && val("wechat_mp_template_id")));
    const miniReady =
      (isTrue(val("custom_webhook_enabled")) && Boolean(val("custom_webhook_url"))) ||
      (isTrue(val("wx_mini_enabled")) && Boolean(val("wx_mini_appid") && val("wx_mini_template_id")));

    return [
      { id: "feishu", label: "飞书推送", icon: Send, ready: feishuReady, hint: feishuHint },
      { id: "bark", label: "Bark (iOS)", icon: Smartphone, ready: barkReady },
      { id: "dingtalk", label: "钉钉机器人", icon: Bell, ready: dingtalkReady },
      { id: "mp", label: "公众号推送", icon: MessageSquare, ready: mpReady },
      { id: "mini", label: "小程序推送", icon: Blocks, ready: miniReady },
    ];
  }, [globalSettings, detail]);

  const readyChannelCount = useMemo(
    () => channelSummary.filter((c) => c.ready).length,
    [channelSummary]
  );

  const selectedRuntime = useMemo(
    () => status.schemes?.find((s) => s.id === selectedId),
    [status.schemes, selectedId]
  );

  function handleLockNow() {
    clearStoredToken();
    setForceLocked(true);
    setModal(null);
    toast.info("控制台已锁定");
  }

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-xs text-muted-foreground">
        正在加载控制台...
      </div>
    );
  }

  if (!isAuthed) {
    return (
      <LockScreen
        theme={theme}
        onToggleTheme={() => setTheme(theme === "dark" ? "light" : "dark")}
        onUnlocked={() => {
          setForceLocked(false);
          refetchAuth();
        }}
      />
    );
  }

  const metrics = [
    {
      label: "监控方案数",
      value: system?.total_schemes ?? schemes.length,
      sublabel: `共 ${system?.total_keywords ?? 0} 条关键词规则`,
      icon: ListChecks,
      tint: {
        box: "border-blue-500/20 bg-blue-500/10 text-blue-500",
        glow: "bg-blue-500/15",
      },
    },
    {
      label: "启用方案",
      value: system?.active_schemes ?? 0,
      sublabel: `${readyChannelCount} 个推送通道就绪`,
      icon: CheckCircle2,
      tint: {
        box: "border-emerald-500/20 bg-emerald-500/10 text-emerald-500",
        glow: "bg-emerald-500/15",
      },
    },
    {
      label: "运行中任务",
      value: status.running_tasks ?? 0,
      sublabel: status.running ? "后台引擎持续巡检" : "当前待机",
      icon: Activity,
      tint: {
        box: "border-amber-500/20 bg-amber-500/10 text-amber-500",
        glow: "bg-amber-500/15",
      },
    },
    {
      label: "安全快照数",
      value: system?.snapshots_count ?? 0,
      sublabel: "点击管理备份防丢",
      icon: ShieldCheck,
      tint: {
        box: "border-teal-500/20 bg-teal-500/10 text-teal-500",
        glow: "bg-teal-500/15",
      },
      onClick: () => setModal({ type: "backup", tab: "snapshots" }),
    },
  ];

  async function handleCreateScheme(payload) {
    try {
      const res = await createSchemeMut.mutateAsync(payload);
      setModal(null);
      toast.success("方案已创建");
      if (res.data?.id) setSelectedId(res.data.id);
    } catch (e) { toast.error(`创建失败：${e.message}`); }
  }

  async function handleUpdateScheme(payload) {
    try {
      await updateSchemeMut.mutateAsync({ id: payload.id, ...payload });
      setModal(null);
      toast.success("方案已更新");
    } catch (e) { toast.error(`更新失败：${e.message}`); }
  }

  async function handleToggleScheme(scheme) {
    try {
      await updateSchemeMut.mutateAsync({ id: scheme.id, is_active: !scheme.is_active });
      toast.success(scheme.is_active ? "方案已停用" : "方案已启用");
    } catch (e) { toast.error(`操作失败：${e.message}`); }
  }

  async function handleDeleteScheme(id) {
    if (!window.confirm("确定删除这个方案和相关历史记录吗？")) return;
    try {
      await deleteSchemeMut.mutateAsync(id);
      setSelectedId(null);
      toast.success("方案已删除");
    } catch (e) { toast.error(`删除失败：${e.message}`); }
  }

  async function handleScanNow(id) {
    try {
      const res = await scanNowMut.mutateAsync(id);
      toast.success(res.message || "巡检完成");
    } catch (e) { toast.error(`巡检失败：${e.message}`); }
  }

  async function handleAddKeyword(payload) {
    try {
      await addKeywordMut.mutateAsync(payload);
      setModal(null);
      toast.success("关键词已添加");
    } catch (e) { toast.error(`添加失败：${e.message}`); }
  }

  async function handleUpdateKeyword(payload) {
    try {
      await updateKeywordMut.mutateAsync(payload);
      setModal(null);
      toast.success("关键词已更新");
    } catch (e) { toast.error(`更新失败：${e.message}`); }
  }

  async function handleDeleteKeyword(id) {
    if (!window.confirm("确定删除这个关键词吗？")) return;
    try {
      await deleteKeywordMut.mutateAsync(id);
      toast.success("关键词已删除");
    } catch (e) { toast.error(`删除失败：${e.message}`); }
  }

  async function handleRestartScheme(id) {
    try {
      const res = await restartSchemeMut.mutateAsync(id);
      toast.success(res.message || "方案监控已重启");
    } catch (e) { toast.error(`重启失败：${e.message}`); }
  }

  async function handleConvertProductRebate(productId) {
    try {
      const res = await convertProdRebateMut.mutateAsync(productId);
      if (res.converted) toast.success(res.message);
      else toast.info(res.message);
    } catch (e) { toast.error(`转链失败：${e.message}`); }
  }

  return (
    <SidebarProvider>
      <AppSidebar
        schemes={schemes}
        status={status}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onToggle={handleToggleScheme}
        onNewScheme={() => setModal({ type: "scheme", mode: "create" })}
        onOpenPresets={() => setModal({ type: "presets" })}
        onOpenRebate={() => setModal({ type: "rebate", tab: "washer" })}
        onOpenBackup={() => setModal({ type: "backup", tab: "backup" })}
      />

      <SidebarInset>
        {/* Top bar */}
        <header className="glass-surface sticky top-0 z-30 flex shrink-0 flex-wrap items-center gap-1.5 border-b border-border/75 px-3 py-2 sm:h-15 sm:flex-nowrap sm:gap-2 sm:px-5 sm:py-0">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-1 h-4" />
          <div className="flex flex-1 items-center gap-2 overflow-hidden">
            <h1 className="truncate text-[15px] font-semibold tracking-tight sm:text-base">好价 & 羊毛线报雷达</h1>
            {status.running && (
              <Badge variant="success" className="shrink-0 gap-1.5 px-2 py-0.5 text-[11px]">
                <span className="flex size-1.5 rounded-full bg-emerald-500 animate-pulse" />
                运行中
              </Badge>
            )}
          </div>
          <div className="flex basis-full flex-wrap items-center gap-1.5 sm:basis-auto sm:flex-nowrap">
            <Button
              variant="outline"
              size="sm"
              className="hidden md:inline-flex"
              onClick={() => setModal({ type: "presets" })}
            >
              <Layers size={14} className="text-primary" /> 品类模板库
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setModal({ type: "rebate", tab: "config" })}
            >
              <CircleDollarSign size={14} className="text-amber-500" />
              返利省钱
              {rebateEnabled && (
                <span className="ml-0.5 size-1.5 rounded-full bg-emerald-500" title="自动返利转链已开启" />
              )}
            </Button>
            <Button
              variant={readyChannelCount > 0 ? "outline" : "default"}
              size="sm"
              onClick={() => setModal({ type: "notify", tab: "feishu" })}
            >
              <Bell size={14} />
              推送配置
              {readyChannelCount > 0 && (
                <Badge variant="success" className="ml-0.5 px-1.5 py-0 text-[10px]">{readyChannelCount}</Badge>
              )}
            </Button>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="outline"
                  size="sm"
                  className="relative hidden sm:inline-flex"
                  onClick={() => setModal({ type: "backup", tab: "backup" })}
                >
                  <ShieldCheck size={14} className="text-emerald-500" />
                  备份与密码
                  {usingDefaultPassword && (
                    <span className="ml-0.5 size-1.5 rounded-full bg-amber-500" title="仍在使用默认密码 adminadmin" />
                  )}
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                {usingDefaultPassword ? "配置备份防丢 / 当前仍为默认密码 adminadmin" : "配置备份防丢与密码设置"}
              </TooltipContent>
            </Tooltip>
            <div className="flex items-center gap-0.5 rounded-lg border border-border/60 bg-background/50 p-0.5">
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" className="size-7 rounded-md" onClick={() => qc.invalidateQueries()}>
                    <RefreshCw size={15} />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>刷新数据</TooltipContent>
              </Tooltip>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" className="size-7 rounded-md" onClick={() => setModal({ type: "settings" })}>
                    <Settings size={15} />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>数据源与系统设置</TooltipContent>
              </Tooltip>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" className="size-7 rounded-md" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
                    {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
                  </Button>
                </TooltipTrigger>
                <TooltipContent>切换亮/暗主题</TooltipContent>
              </Tooltip>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="ghost" size="icon" className="size-7 rounded-md" onClick={handleLockNow}>
                    <Lock size={14} />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>锁定面板</TooltipContent>
              </Tooltip>
            </div>
          </div>
        </header>

        {/* Main content */}
        <div className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col gap-5 p-4 sm:p-6">
          <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {metrics.map(({ label, value, sublabel, icon, tint, onClick }) => (
              <MetricCard key={label} label={label} value={value} sublabel={sublabel} icon={icon} tint={tint} onClick={onClick} />
            ))}
          </section>

          {selectedId ? (
            detailLoading && !detail ? (
              <DetailSkeleton />
            ) : detail ? (
              <DetailView
                detail={detail}
                selectedRuntime={selectedRuntime}
                channelSummary={channelSummary}
                scanning={scanNowMut.isPending}
                convertingProduct={convertProdRebateMut.isPending}
                onEdit={(d) => setModal({ type: "scheme", mode: "edit", data: d })}
                onToggle={handleToggleScheme}
                onScanNow={handleScanNow}
                onRestart={handleRestartScheme}
                onDelete={handleDeleteScheme}
                onAddKeyword={() => setModal({ type: "keyword", mode: "create" })}
                onEditKeyword={(kw) => setModal({ type: "keyword", mode: "edit", data: kw })}
                onDeleteKeyword={handleDeleteKeyword}
                onConvertProductRebate={handleConvertProductRebate}
                onOpenNotifyTab={(tabId) => setModal({ type: "notify", tab: tabId })}
              />
            ) : (
              <DetailSkeleton />
            )
          ) : (
            <WelcomeView
              onNewScheme={() => setModal({ type: "scheme", mode: "create" })}
              onOpenPresets={() => setModal({ type: "presets" })}
            />
          )}

          <footer className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-3 text-[11px] text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <span className={`flex size-1.5 rounded-full ${status.running ? "bg-emerald-500 animate-pulse" : "bg-muted-foreground/40"}`} />
              {status.running_tasks ? `${status.running_tasks} 个监控方案运行中` : "监控待机"}
              <span>· 监控总关键词 {system?.total_keywords ?? 0} 个</span>
            </span>
            <span className="font-mono text-[11px] opacity-80">
              数据目录: {system?.data_dir || "/app/data"}（升级镜像热备防丢）
            </span>
          </footer>
        </div>
      </SidebarInset>

      {/* Modals */}
      {modal?.type === "scheme" && (
        <SchemeModal
          mode={modal.mode}
          initial={modal.data}
          onClose={() => setModal(null)}
          onSubmit={modal.mode === "edit" ? handleUpdateScheme : handleCreateScheme}
        />
      )}
      {modal?.type === "keyword" && (
        <KeywordModal
          mode={modal.mode}
          initial={modal.data}
          onClose={() => setModal(null)}
          onSubmit={modal.mode === "edit" ? handleUpdateKeyword : handleAddKeyword}
        />
      )}
      {modal?.type === "presets" && (
        <PresetLibraryModal
          onClose={() => setModal(null)}
          onImported={(newId) => {
            if (newId) setSelectedId(newId);
          }}
        />
      )}
      {modal?.type === "notify" && (
        <NotifyCenterModal
          initialTab={modal.tab || "feishu"}
          onClose={() => setModal(null)}
        />
      )}
      {modal?.type === "backup" && (
        <BackupSecurityModal
          initialTab={modal.tab || "backup"}
          usingDefaultPassword={usingDefaultPassword}
          onClose={() => setModal(null)}
        />
      )}
      {modal?.type === "rebate" && (
        <RebateModal
          initialTab={modal.tab || "config"}
          onClose={() => setModal(null)}
        />
      )}
      {modal?.type === "settings" && <SettingsModal onClose={() => setModal(null)} />}
    </SidebarProvider>
  );
}
