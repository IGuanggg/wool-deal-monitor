import React, { useState, useMemo, useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Activity, Bell, CheckCircle2, CircleDollarSign, Clock3, ExternalLink, Layers,
  ListChecks, Lock, Moon, PackageOpen, Play, Plus, RefreshCw, Search,
  Settings, ShieldCheck, Smartphone, Sparkles, Sun, Tag, Trash2, Wand2, Zap,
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

const SCOPE_LABELS = {
  all: "三源",
  smzdm: "值得买",
  xianbao: "线报源",
  hxm5: "线报屋",
};

const CHANNEL_META = {
  feishu: { icon: "🐦", label: "飞书", badgeClass: "border-sky-500/40 bg-sky-500/10 text-sky-500" },
  bark: { icon: "📱", label: "Bark", badgeClass: "border-emerald-500/40 bg-emerald-500/10 text-emerald-500" },
  dingtalk: { icon: "💬", label: "钉钉", badgeClass: "border-blue-500/40 bg-blue-500/10 text-blue-500" },
  wxpusher: { icon: "📢", label: "WxPusher", badgeClass: "border-green-500/40 bg-green-500/10 text-green-500" },
  pushplus: { icon: "📢", label: "PushPlus", badgeClass: "border-green-500/40 bg-green-500/10 text-green-500" },
  wechat_mp: { icon: "💚", label: "公众号", badgeClass: "border-green-500/40 bg-green-500/10 text-green-500" },
  wx_mini: { icon: "🧩", label: "小程序", badgeClass: "border-violet-500/40 bg-violet-500/10 text-violet-500" },
  custom_webhook: { icon: "🔗", label: "Webhook", badgeClass: "border-amber-500/40 bg-amber-500/10 text-amber-500" },
  wechat: { icon: "💬", label: "微信", badgeClass: "border-green-500/40 bg-green-500/10 text-green-500" },
};

function isDirectEcommerceUrl(url = "") {
  return /(jd\.com|3\.cn|taobao\.com|tmall\.com|tb\.cn|yangkeduo\.com|pinduoduo\.com|vip\.com)/i.test(String(url));
}

function moneyRange(keyword) {
  if (!keyword) return "不限";
  if ((keyword.price_min || 0) <= 0 && Number(keyword.price_max) >= 999999) return "不限价格";
  const maxStr = Number(keyword.price_max) >= 999999 ? "不限" : `¥${keyword.price_max}`;
  return `¥${keyword.price_min || 0} ~ ${maxStr}`;
}

function stripTags(value = "") {
  return String(value).replace(/<[^>]+>/g, "").trim();
}

function isTrue(val, def = false) {
  if (val === undefined || val === null || val === "") return def;
  return ["true", "1", "yes", "on"].includes(String(val).toLowerCase());
}

/* ---------- AppSidebar ---------- */
function AppSidebar({ schemes, status, selectedId, onSelect, onToggle, onNewScheme, onOpenPresets, onOpenRebate, onOpenBackup }) {
  return (
    <Sidebar collapsible="icon" variant="inset">
      <SidebarHeader>
        <div className="flex items-center gap-2 px-2 py-1 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-primary to-emerald-500 text-white shadow-md group-data-[collapsible=icon]:size-7">
            <Sparkles size={18} className="group-data-[collapsible=icon]:size-4" />
          </div>
          <div className="flex flex-col group-data-[collapsible=icon]:hidden">
            <strong className="text-sm">好价 & 羊毛雷达</strong>
            <span className="text-xs text-muted-foreground">个人私有监控台</span>
          </div>
        </div>
        <div className="flex flex-col gap-1.5 px-2 pt-1 group-data-[collapsible=icon]:hidden">
          <Button variant="secondary" size="sm" className="w-full justify-start gap-2 text-xs" onClick={onOpenPresets}>
            <Layers size={14} /> 内置多品类模板库
          </Button>
          <Button variant="outline" size="sm" className="w-full justify-start gap-2 text-xs" onClick={onOpenRebate}>
            <Wand2 size={14} className="text-amber-500" /> 自购返利 & 在线洗链
          </Button>
          <Button variant="outline" size="sm" className="w-full justify-start gap-2 text-xs" onClick={onOpenBackup}>
            <ShieldCheck size={14} className="text-emerald-500" /> 备份防丢 & 密码设置
          </Button>
        </div>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>
            <span className="flex items-center gap-1.5">
              <Search size={14} />
              {schemes.length ? `${schemes.length} 个监控方案` : "暂无方案"}
            </span>
          </SidebarGroupLabel>
          <SidebarGroupAction onClick={onNewScheme} title="新建方案">
            <Plus size={16} />
            <span className="sr-only">新建方案</span>
          </SidebarGroupAction>
          <SidebarGroupContent>
            <SidebarMenu>
              {schemes.map((scheme) => {
                const runtimeScheme = status.schemes?.find((item) => item.id === scheme.id);
                const isRunning = runtimeScheme?.is_running;
                return (
                  <SidebarMenuItem key={scheme.id}>
                    <SidebarMenuButton
                      isActive={selectedId === scheme.id}
                      onClick={() => onSelect(scheme.id)}
                      tooltip={scheme.name}
                      className="h-12"
                    >
                      <span className={`flex size-2 shrink-0 rounded-full ${
                        isRunning ? "bg-green-500 shadow-[0_0_0_3px_rgba(34,197,94,0.2)]" :
                        scheme.is_active ? "bg-amber-500" : "bg-muted-foreground/40"
                      }`} />
                      <span className="flex flex-1 flex-col overflow-hidden">
                        <span className="truncate font-medium">{scheme.name}</span>
                        <span className="text-xs text-muted-foreground">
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
                      <SidebarMenuBadge>
                        {runtimeScheme.notification_stats.success}
                      </SidebarMenuBadge>
                    )}
                  </SidebarMenuItem>
                );
              })}
              {!schemes.length && (
                <div className="flex flex-col items-center gap-2 p-4 text-center text-muted-foreground">
                  <PackageOpen size={24} />
                  <span className="text-xs">从模板库导入或新建方案</span>
                </div>
              )}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <div className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-xs text-muted-foreground group-data-[collapsible=icon]:hidden">
          <span className="flex items-center gap-1">
            <Activity size={14} className={status.running ? "text-green-500" : "text-muted-foreground/50"} />
            {status.running_tasks ? `${status.running_tasks} 任务运行中` : "待机"}
          </span>
          <span className="flex items-center gap-1">
            <Clock3 size={14} />
            三源聚合
          </span>
        </div>
      </SidebarFooter>
    </Sidebar>
  );
}

/* ---------- MetricCard ---------- */
function MetricCard({ label, value, icon: Icon, color, onClick }) {
  return (
    <Card
      onClick={onClick}
      className={`relative overflow-hidden ${onClick ? "cursor-pointer transition-colors hover:border-primary/40" : ""}`}
    >
      <CardContent className="flex items-center gap-3 p-4">
        <div className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${color || "bg-primary/10 text-primary"}`}>
          <Icon size={20} />
        </div>
        <div className="flex flex-col">
          <strong className="text-2xl font-bold tabular-nums">{value}</strong>
          <span className="text-xs text-muted-foreground">{label}</span>
        </div>
      </CardContent>
    </Card>
  );
}

/* ---------- ProductRow ---------- */
function ProductRow({ product, onConvertRebate, converting }) {
  const srcLabel = SOURCE_LABELS[product.source] || "值得买";
  const hasRebate = Boolean(product.rebate_converted);
  const isXianbaoDirect = !hasRebate && ["hxm5", "xianbao", "rss"].includes(product.source) && isDirectEcommerceUrl(product.article_url);
  return (
    <div className="group/prod flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/20 p-3 transition-colors hover:bg-muted/40 hover:border-primary/30">
      <a
        href={product.article_url || "#"}
        target="_blank"
        rel="noreferrer"
        className="min-w-0 flex-1 no-underline"
      >
        <div className="flex items-center gap-1.5">
          <Badge variant="outline" className="px-1.5 py-0 text-[10px]">
            {srcLabel}
          </Badge>
          {hasRebate && (
            <Badge variant="success" className="px-1.5 py-0 text-[10px]">
              💸 {product.rebate_info || "已走返利"}
            </Badge>
          )}
          {isXianbaoDirect && (
            <Badge variant="secondary" className="px-1.5 py-0 text-[10px]">
              🚀 已直达
            </Badge>
          )}
          <strong className="block truncate text-sm group-hover/prod:text-primary transition-colors">
            {product.article_title}
          </strong>
        </div>
        <span className="mt-0.5 block text-xs text-muted-foreground">
          命中: {product.keyword} · {product.article_mall || "精选渠道"} · {product.article_date || ""}
        </span>
      </a>
      <div className="flex shrink-0 items-center gap-2">
        {!hasRebate && onConvertRebate && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={converting}
            className="h-6 px-2 text-[11px] text-amber-500 opacity-75 hover:opacity-100"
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
          className="flex items-center gap-1.5 no-underline"
        >
          <span className="font-bold text-rose-400 text-sm">{stripTags(product.article_price || "见详情")}</span>
          {product.article_url && <ExternalLink size={14} className="text-muted-foreground group-hover/prod:text-primary transition-colors" />}
        </a>
      </div>
    </div>
  );
}

/* ---------- KeywordRow ---------- */
function KeywordRow({ keyword, onEdit, onDelete }) {
  const scopeLabel = SCOPE_LABELS[keyword.source_scope || "all"] || "三源";
  return (
    <div className="group/kw flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/20 p-3 transition-colors hover:bg-muted/40">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <strong className="truncate text-sm">{keyword.keyword}</strong>
          <Badge variant="secondary" className="px-1.5 py-0 text-[10px]">{scopeLabel}</Badge>
          <span className="text-xs font-medium text-rose-400">{moneyRange(keyword)}</span>
        </div>
        <div className="mt-0.5 flex flex-wrap gap-2 text-xs text-muted-foreground">
          {keyword.must_contain && <span className="truncate">必含: {keyword.must_contain}</span>}
          {keyword.exclude_words && <span className="truncate">排除: {keyword.exclude_words}</span>}
          {!keyword.must_contain && !keyword.exclude_words && <span>无附加词组限制</span>}
        </div>
      </div>
      <div className="flex shrink-0 gap-1 opacity-80 transition-opacity group-hover/kw:opacity-100">
        <Button variant="ghost" size="sm" className="h-7 px-2 text-xs" onClick={() => onEdit(keyword)}>编辑</Button>
        <Button variant="ghost" size="sm" className="h-7 px-2 text-xs text-destructive" onClick={() => onDelete(keyword.id)}>删除</Button>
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
  return (
    <div className="flex flex-col gap-4">
      <Card className="relative overflow-hidden border bg-gradient-to-br from-primary/10 via-muted/50 to-muted">
        <div className="absolute right-0 top-0 h-32 w-32 rounded-full bg-primary/5 blur-3xl" />
        <CardContent className="relative flex flex-wrap items-center justify-between gap-4 p-6">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2">
              <Badge variant={selectedRuntime?.is_running ? "success" : detail.is_active ? "warning" : "secondary"}>
                {selectedRuntime?.is_running ? "正在监控" : detail.is_active ? "已启用" : "已停用"}
              </Badge>
              {selectedRuntime?.is_running && (
                <span className="flex items-center gap-1 text-xs text-green-500">
                  <Zap size={12} /> 实时三源轮询
                </span>
              )}
            </div>
            <h2 className="text-2xl font-bold">{detail.name}</h2>
            {detail.description && (
              <p className="max-w-2xl text-xs text-muted-foreground">{detail.description}</p>
            )}
            <p className="text-sm text-muted-foreground">
              {detail.keywords?.length || 0} 个关键词 · 每 {detail.refresh_interval}s 刷新 · 今日成功推送 {detail.notification_stats?.success || 0} 条
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => onScanNow(detail.id)} disabled={scanning}>
              <Play size={15} /> {scanning ? "巡检中..." : "立即巡检"}
            </Button>
            <Button
              variant={detail.is_active ? "default" : "outline"}
              onClick={() => onToggle(detail)}
            >
              {detail.is_active ? "启用中" : "已停用"}
            </Button>
            <Button variant="outline" onClick={() => onEdit(detail)}>编辑</Button>
            <Button variant="outline" onClick={() => onRestart(detail.id)}>
              <RefreshCw size={15} /> 重启
            </Button>
            <Button variant="destructive" onClick={() => onDelete(detail.id)}>
              <Trash2 size={15} /> 删除
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
            <div>
              <CardTitle className="text-base">监控关键词与过滤规则</CardTitle>
              <CardDescription>支持价格区间、必含特征词与黑名单排除</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={onAddKeyword}>
              <Plus size={14} /> 添加关键词
            </Button>
          </CardHeader>
          <CardContent className="flex max-h-[420px] flex-col gap-2 overflow-auto pt-0">
            {(detail.keywords || []).map((kw) => (
              <KeywordRow key={kw.id} keyword={kw} onEdit={onEditKeyword} onDelete={onDeleteKeyword} />
            ))}
            {!detail.keywords?.length && (
              <div className="flex flex-col items-center gap-2 p-8 text-center text-muted-foreground">
                <PackageOpen size={24} />
                <span className="text-sm">还没有关键词，点击右上角添加</span>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">最近抓到的好价 / 线报</CardTitle>
            <CardDescription>首次巡检自动入库建立去重基线，后续新上车商品触发推送</CardDescription>
          </CardHeader>
          <CardContent className="flex max-h-[420px] flex-col gap-2 overflow-auto pt-0">
            {(detail.recent_products || []).map((product) => (
              <ProductRow
                key={product.id}
                product={product}
                converting={convertingProduct}
                onConvertRebate={onConvertProductRebate}
              />
            ))}
            {!detail.recent_products?.length && (
              <div className="flex flex-col items-center gap-2 p-8 text-center text-muted-foreground">
                <PackageOpen size={24} />
                <span className="text-sm">暂无记录，可点击上方「立即巡检」马上抓取一轮</span>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
          <div>
            <CardTitle className="text-base">实时推送通道状态</CardTitle>
            <CardDescription>点击任意通道即可配置密钥或发送测试消息</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => onOpenNotifyTab("bark")}>
            <Bell size={14} /> 打开推送配置中心
          </Button>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
            {channelSummary.map((ch) => (
              <button
                key={ch.id}
                type="button"
                onClick={() => onOpenNotifyTab(ch.id)}
                className="flex items-center justify-between rounded-lg border border-border bg-muted/20 px-3 py-2.5 text-left transition-colors hover:bg-muted/40"
              >
                <div className="flex items-center gap-2">
                  <span className={`size-2.5 rounded-full ${ch.ready ? "bg-green-500" : "bg-muted-foreground/40"}`} />
                  <div>
                    <div className="text-xs font-medium">{ch.label}</div>
                    <div className="text-[11px] text-muted-foreground">{ch.hint || (ch.ready ? "已就绪" : "点击配置")}</div>
                  </div>
                </div>
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {(detail.notification_logs || []).length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">最近通知推送记录</CardTitle>
            <CardDescription>展示最近 30 条各渠道送达情况（含 🐦 飞书 / Bark / 钉钉 / 公众号 / 小程序）</CardDescription>
          </CardHeader>
          <CardContent className="flex max-h-[260px] flex-col gap-1.5 overflow-auto pt-0">
            {(detail.notification_logs || []).map((log) => {
              const meta = CHANNEL_META[log.notification_type] || {
                icon: "🔔",
                label: log.notification_type || "未知渠道",
                badgeClass: "border-border bg-muted/40 text-muted-foreground",
              };
              const isOk = log.status === "success";
              return (
                <div
                  key={log.id}
                  className="flex items-center justify-between gap-2 rounded-md border border-border/70 bg-muted/15 px-3 py-2 text-xs"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    <span className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${meta.badgeClass}`}>
                      <span>{meta.icon}</span>
                      <span>{meta.label}</span>
                    </span>
                    <span className="truncate text-foreground">
                      {log.article_title || `商品 #${log.product_id}`}
                    </span>
                    {!isOk && log.error_message && (
                      <span className="hidden truncate text-[11px] text-destructive sm:inline" title={log.error_message}>
                        ({log.error_message})
                      </span>
                    )}
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Badge variant={isOk ? "success" : "destructive"} className="px-1.5 py-0 text-[10px]">
                      {isOk ? "成功" : "失败"}
                    </Badge>
                    <span className="text-[11px] text-muted-foreground tabular-nums">
                      {String(log.sent_at || "").slice(5, 16)}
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
    <div className="flex min-h-[460px] flex-col items-center justify-center gap-6 text-center">
      <div className="flex size-20 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-emerald-500 text-white shadow-xl">
        <Sparkles size={36} />
      </div>
      <div className="flex flex-col gap-2">
        <h2 className="text-2xl font-bold">开始监控母婴试用与多品类好价</h2>
        <p className="max-w-lg text-sm text-muted-foreground">
          支持「什么值得买 + 线报酷 + 线报屋推送 + 自定义 RSS」多源聚合监控，秒推飞书、Bark、钉钉、微信公众号与小程序。
        </p>
      </div>
      <div className="flex flex-wrap justify-center gap-3">
        <Button size="lg" onClick={onOpenPresets}>
          <Layers size={18} /> 从内置品类模板库一键导入
        </Button>
        <Button size="lg" variant="outline" onClick={onNewScheme}>
          <Plus size={18} /> 手动新建方案
        </Button>
      </div>
    </div>
  );
}

/* ---------- DetailSkeleton ---------- */
function DetailSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardContent className="p-6">
          <Skeleton className="mb-3 h-6 w-24" />
          <Skeleton className="mb-2 h-8 w-48" />
          <Skeleton className="h-4 w-64" />
        </CardContent>
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {Array.from({ length: 2 }).map((_, i) => (
          <Card key={i}>
            <CardHeader className="pb-3">
              <Skeleton className="h-5 w-20" />
              <Skeleton className="h-4 w-32" />
            </CardHeader>
            <CardContent className="flex flex-col gap-2 pt-0">
              {Array.from({ length: 3 }).map((_, j) => (
                <Skeleton key={j} className="h-14 w-full" />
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
      ? (detail?.feishu_chat_id ? "方案分群(应用)" : detail?.feishu_webhook ? "方案专属群" : feishuAppReady ? "应用直发" : "群机器人")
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
      { id: "bark", label: "📱 Bark (iOS)", ready: barkReady },
      { id: "feishu", label: "🐦 飞书推送", ready: feishuReady, hint: feishuHint },
      { id: "dingtalk", label: "💬 钉钉机器人", ready: dingtalkReady },
      { id: "mp", label: "📢 公众号推送", ready: mpReady },
      { id: "mini", label: "🧩 小程序推送", ready: miniReady },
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
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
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
    { label: "监控方案数", value: system?.total_schemes ?? schemes.length, icon: ListChecks, color: "bg-blue-500/10 text-blue-500" },
    { label: "启用方案", value: system?.active_schemes ?? 0, icon: CheckCircle2, color: "bg-green-500/10 text-green-500" },
    { label: "运行中任务", value: status.running_tasks ?? 0, icon: Activity, color: "bg-amber-500/10 text-amber-500" },
    {
      label: "安全快照数",
      value: system?.snapshots_count ?? 0,
      icon: ShieldCheck,
      color: "bg-emerald-500/10 text-emerald-500",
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
        <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center gap-2 border-b border-border bg-background/80 px-4 backdrop-blur-sm">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-2 h-4" />
          <div className="flex flex-1 items-center gap-2 overflow-hidden">
            <h1 className="truncate text-base font-semibold sm:text-lg">好价 & 羊毛线报雷达</h1>
            {status.running && (
              <Badge variant="success" className="shrink-0 gap-1">
                <span className="flex size-1.5 rounded-full bg-green-500 animate-pulse" />
                运行中
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-1.5">
            <Button
              variant="outline"
              size="sm"
              className="hidden md:inline-flex"
              onClick={() => setModal({ type: "presets" })}
            >
              <Layers size={15} /> 品类模板库
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setModal({ type: "rebate", tab: "config" })}
            >
              <CircleDollarSign size={15} className="text-amber-500" />
              返利省钱
              {rebateEnabled && (
                <span className="ml-0.5 size-2 rounded-full bg-green-500" title="自动返利转链已开启" />
              )}
            </Button>
            <Button
              variant={readyChannelCount > 0 ? "outline" : "default"}
              size="sm"
              onClick={() => setModal({ type: "notify", tab: "bark" })}
            >
              <Smartphone size={15} />
              推送配置
              {readyChannelCount > 0 && (
                <Badge variant="success" className="ml-1 px-1.5 py-0 text-[10px]">{readyChannelCount}</Badge>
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
                  <ShieldCheck size={15} className="text-emerald-500" />
                  备份与密码
                  {usingDefaultPassword && (
                    <span className="ml-0.5 size-2 rounded-full bg-amber-500" title="仍在使用默认密码 adminadmin" />
                  )}
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                {usingDefaultPassword ? "配置备份防丢 / 当前仍为默认密码 adminadmin" : "配置备份防丢与密码设置"}
              </TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" onClick={() => qc.invalidateQueries()}>
                  <RefreshCw size={18} />
                </Button>
              </TooltipTrigger>
              <TooltipContent>刷新数据</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" onClick={() => setModal({ type: "settings" })}>
                  <Settings size={18} />
                </Button>
              </TooltipTrigger>
              <TooltipContent>数据源与系统设置</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
                  {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
                </Button>
              </TooltipTrigger>
              <TooltipContent>切换亮/暗主题</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" onClick={handleLockNow}>
                  <Lock size={17} />
                </Button>
              </TooltipTrigger>
              <TooltipContent>锁定面板</TooltipContent>
            </Tooltip>
          </div>
        </header>

        {/* Main content */}
        <div className="flex flex-1 flex-col gap-4 p-4">
          <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {metrics.map(({ label, value, icon: Icon, color, onClick }) => (
              <MetricCard key={label} label={label} value={value} icon={Icon} color={color} onClick={onClick} />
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

          <footer className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-2 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <span className={`flex size-1.5 rounded-full ${status.running ? "bg-green-500 animate-pulse" : "bg-muted-foreground/40"}`} />
              {status.running_tasks ? `${status.running_tasks} 个监控方案运行中` : "监控待机"}
              <span>· 监控总关键词 {system?.total_keywords ?? 0} 个</span>
            </span>
            <span>持久化目录: {system?.data_dir || "/app/data"}（升级镜像自动热备防丢）</span>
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
          initialTab={modal.tab || "bark"}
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
