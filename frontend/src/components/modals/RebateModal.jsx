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
  useGlobalSettings,
  useUpdateSettings,
  useCheckRebateConfig,
  useConvertRebate,
} from "@/helpers/api";
import {
  AlertTriangle, CheckCircle2, CircleDollarSign, Copy, ExternalLink,
  Sparkles, Stethoscope, Wand2, Wrench, XCircle,
} from "lucide-react";
import { toast } from "sonner";

function asBool(v, fallback = false) {
  if (v === undefined || v === null || v === "") return fallback;
  return ["true", "1", "yes", "on"].includes(String(v).toLowerCase());
}

function StatusIcon({ status }) {
  if (status === "ok") return <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-emerald-500" />;
  if (status === "warning") return <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-500" />;
  return <XCircle size={15} className="mt-0.5 shrink-0 text-destructive" />;
}

export default function RebateModal({ initialTab = "config", onClose }) {
  const { data: settings } = useGlobalSettings();
  const updateMut = useUpdateSettings();
  const checkMut = useCheckRebateConfig();
  const convertMut = useConvertRebate();

  const [tab, setTab] = useState(initialTab);
  const [washInput, setWashInput] = useState("");
  const [washResult, setWashResult] = useState(null);
  const [diagReport, setDiagReport] = useState(null);

  const [form, setForm] = useState({
    rebate_enabled: false,
    rebate_skip_smzdm: true,
    tb_pid: "",
    tb_relation_id: "",
    jd_union_id: "",
    jd_union_position_id: "",
    pdd_pid: "",
    tbk_app_key: "",
    tbk_app_secret: "",
    tbk_site_id: "",
    tbk_adzone_id: "",
    zhetaoke_appkey: "",
    zhetaoke_sid: "",
    dingdanxia_apikey: "",
    jd_union_app_key: "",
    jd_union_app_secret: "",
    jd_union_site_id: "",
    jd_union_sub_union_id: "",
    custom_rebate_api_url: "",
    custom_rebate_api_token: "",
    custom_rebate_body_template: "",
  });

  useEffect(() => {
    if (!settings) return;
    const val = (k, def = "") => settings[k]?.value ?? def;
    setForm({
      rebate_enabled: asBool(val("rebate_enabled"), false),
      rebate_skip_smzdm: asBool(val("rebate_skip_smzdm", "true"), true),
      tb_pid: val("tb_pid"),
      tb_relation_id: val("tb_relation_id"),
      jd_union_id: val("jd_union_id"),
      jd_union_position_id: val("jd_union_position_id"),
      pdd_pid: val("pdd_pid"),
      tbk_app_key: val("tbk_app_key"),
      tbk_app_secret: val("tbk_app_secret"),
      tbk_site_id: val("tbk_site_id"),
      tbk_adzone_id: val("tbk_adzone_id"),
      zhetaoke_appkey: val("zhetaoke_appkey"),
      zhetaoke_sid: val("zhetaoke_sid"),
      dingdanxia_apikey: val("dingdanxia_apikey"),
      jd_union_app_key: val("jd_union_app_key"),
      jd_union_app_secret: val("jd_union_app_secret"),
      jd_union_site_id: val("jd_union_site_id"),
      jd_union_sub_union_id: val("jd_union_sub_union_id"),
      custom_rebate_api_url: val("custom_rebate_api_url"),
      custom_rebate_api_token: val("custom_rebate_api_token"),
      custom_rebate_body_template: val("custom_rebate_body_template"),
    });
  }, [settings]);

  async function handleSave(e) {
    e.preventDefault();
    try {
      await updateMut.mutateAsync(form);
      toast.success("自购返利转链配置已保存");
      onClose();
    } catch (err) {
      toast.error(`保存失败：${err.message}`);
    }
  }

  async function handleDiagnose() {
    try {
      const res = await checkMut.mutateAsync({ override_config: form });
      const report = res.data;
      setDiagReport(report);
      if (report?.overall === "ok") {
        toast.success(report.summary || "全部检测通过！");
      } else if (report?.overall === "warning") {
        toast.warning(report.summary || "存在提醒项，请查看下方报告");
      } else {
        toast.error(report?.summary || "发现配置错误，请核对下方红叉项");
      }
    } catch (err) {
      toast.error(`检测请求失败：${err.message}`);
    }
  }

  async function handleManualWash() {
    if (!washInput.trim()) {
      return toast.warning("请粘贴商品链接、淘口令或值得买/线报酷链接");
    }
    try {
      const res = await convertMut.mutateAsync({
        text: washInput.trim(),
        override_config: { ...form, rebate_enabled: true },
      });
      setWashResult(res.data);
      if (res.data?.converted) {
        toast.success(res.message || "已成功转成你的专属返利链接！");
      } else {
        toast.info(res.message || "已完成剥壳解析");
      }
    } catch (err) {
      toast.error(`转链失败：${err.message}`);
    }
  }

  function copyText(txt, label = "内容") {
    if (!txt) return;
    navigator.clipboard.writeText(txt).then(
      () => toast.success(`${label}已复制到剪贴板`),
      () => toast.warning("复制失败，请手动选中复制")
    );
  }

  const bannerStyle =
    diagReport?.overall === "ok"
      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
      : diagReport?.overall === "warning"
        ? "border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400"
        : "border-destructive/40 bg-destructive/10 text-destructive";

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <CircleDollarSign size={18} className="text-amber-500" />
            自购高佣返利转链 & 在线洗链中心
          </DialogTitle>
          <DialogDescription>
            抓取到值得买/线报酷优惠后，自动剥离原博主推广尾巴并转成你自己的淘宝/京东/拼多多返利链接再推送。填完后可先点左下角「一键检测配置」验证格式与密钥是否有效。
          </DialogDescription>
        </DialogHeader>

        {/* Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          <Button
            type="button"
            size="sm"
            variant={tab === "config" ? "default" : "outline"}
            onClick={() => setTab("config")}
          >
            <Sparkles size={14} /> 聚合转链配置（推荐）
          </Button>
          <Button
            type="button"
            size="sm"
            variant={tab === "advanced" ? "default" : "outline"}
            onClick={() => setTab("advanced")}
          >
            <Wrench size={14} /> 京东官方直连 & 自定义接口
          </Button>
          <Button
            type="button"
            size="sm"
            variant={tab === "washer" ? "default" : "outline"}
            onClick={() => setTab("washer")}
          >
            <Wand2 size={14} /> 在线手动洗链测试
          </Button>
        </div>

        <form onSubmit={handleSave} className="flex flex-col gap-3.5">
          {/* ==================== TAB 1: AGGREGATOR CONFIG ==================== */}
          {tab === "config" && (
            <div className="flex max-h-[380px] flex-col gap-3.5 overflow-y-auto pr-1">
              <div className="flex items-center justify-between rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                <div>
                  <strong className="text-sm">开启抓取新品自动走我的返利</strong>
                  <p className="text-xs text-muted-foreground">
                    开启后，线报屋 / 线报酷 / RSS 推送会自动剥壳提取直达商品链接并转为你的返利短链与专属淘口令，点一下即可领券下单；无返利商品也会直接给剥壳后的直达链接，无需二次进线报网。
                  </p>
                </div>
                <Switch
                  checked={form.rebate_enabled}
                  onCheckedChange={(v) => setForm({ ...form, rebate_enabled: v })}
                />
              </div>

              <div className="flex items-center justify-between rounded-lg border border-border bg-muted/20 p-3">
                <div>
                  <strong className="text-sm">跳过「什么值得买」自动转链（推荐开启）</strong>
                  <p className="text-xs text-muted-foreground">
                    保留什么值得买原文章链接方便查看凑单攻略与评论；仅对线报屋 / 线报酷 / RSS 自动剥壳直达并转返利（列表中仍可随时点单条「转返利」手动洗链）。
                  </p>
                </div>
                <Switch
                  checked={form.rebate_skip_smzdm}
                  onCheckedChange={(v) => setForm({ ...form, rebate_skip_smzdm: v })}
                />
              </div>

              <div className="rounded-lg border border-border bg-muted/15 p-3">
                <strong className="text-xs text-muted-foreground">第一步：填写你在各联盟的推广位 ID（按需填写）</strong>
                <div className="mt-2 grid grid-cols-2 gap-2.5">
                  <div className="grid gap-1">
                    <Label className="text-xs">淘宝联盟三段式 PID</Label>
                    <Input
                      value={form.tb_pid}
                      onChange={(e) => setForm({ ...form, tb_pid: e.target.value })}
                      placeholder="mm_123456_7890_11111"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">淘宝联盟官方 AppKey（推荐，零抽成）</Label>
                    <Input
                      value={form.tbk_app_key}
                      onChange={(e) => setForm({ ...form, tbk_app_key: e.target.value })}
                      placeholder="淘宝开放平台/联盟开放平台的 appkey"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">淘宝联盟官方 AppSecret</Label>
                    <Input
                      type="password"
                      value={form.tbk_app_secret}
                      onChange={(e) => setForm({ ...form, tbk_app_secret: e.target.value })}
                      placeholder="与应用 AppKey 成对，留空则不启用官方直连"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">京东联盟数字 UnionID</Label>
                    <Input
                      value={form.jd_union_id}
                      onChange={(e) => setForm({ ...form, jd_union_id: e.target.value })}
                      placeholder="例如: 1002345678（京粉个人中心查看）"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">拼多多推广位 PID（选填）</Label>
                    <Input
                      value={form.pdd_pid}
                      onChange={(e) => setForm({ ...form, pdd_pid: e.target.value })}
                      placeholder="例如: 8735184_70977074"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">京东子推广位 positionId（选填）</Label>
                    <Input
                      value={form.jd_union_position_id}
                      onChange={(e) => setForm({ ...form, jd_union_position_id: e.target.value })}
                      placeholder="留空自动走默认推广位"
                    />
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <strong className="text-xs text-muted-foreground">
                    第二步：配置聚合转链平台密钥（二选一即可，解决个人难申请阿里妈妈高级接口的问题）
                  </strong>
                  <Badge variant="secondary" className="text-[10px]">个人零门槛</Badge>
                </div>

                <div className="mt-2.5 grid grid-cols-2 gap-2.5">
                  <div className="grid gap-1">
                    <Label className="text-xs">折淘客 AppKey（支持淘宝 + 京东免审）</Label>
                    <Input
                      value={form.zhetaoke_appkey}
                      onChange={(e) => setForm({ ...form, zhetaoke_appkey: e.target.value })}
                      placeholder="zhetaoke.com 免费获取"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">折淘客淘宝授权 SID（转淘宝必填）</Label>
                    <Input
                      value={form.zhetaoke_sid}
                      onChange={(e) => setForm({ ...form, zhetaoke_sid: e.target.value })}
                      placeholder="折淘客后台授权淘宝号后生成的 SID"
                    />
                  </div>
                  <div className="col-span-2 grid gap-1 border-t border-border pt-2">
                    <Label className="text-xs">或：订单侠 ApiKey（支持淘宝 U先隐藏券 + 京东自动配券 + 拼多多）</Label>
                    <Input
                      value={form.dingdanxia_apikey}
                      onChange={(e) => setForm({ ...form, dingdanxia_apikey: e.target.value })}
                      placeholder="dingdanxia.com 个人中心获取 ApiKey（选填）"
                    />
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ==================== TAB 2: OFFICIAL JD & CUSTOM API ==================== */}
          {tab === "advanced" && (
            <div className="flex max-h-[380px] flex-col gap-3.5 overflow-y-auto pr-1">
              <div className="flex flex-col gap-2.5 rounded-lg border border-border bg-muted/15 p-3">
                <div className="flex items-center justify-between">
                  <div>
                    <strong className="text-sm">京东联盟（京粉）官方开放平台直连</strong>
                    <p className="text-xs text-muted-foreground">
                      如你在 union.jd.com 已创建网站/APP 应用，填入后京东商品将优先走官方接口直接转链，零第三方依赖。
                    </p>
                  </div>
                  <Badge variant="outline">官方 0 抽成</Badge>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="grid gap-1">
                    <Label className="text-xs">京东联盟 AppKey</Label>
                    <Input
                      value={form.jd_union_app_key}
                      onChange={(e) => setForm({ ...form, jd_union_app_key: e.target.value })}
                      placeholder="AppKey"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">京东联盟 AppSecret</Label>
                    <Input
                      type="password"
                      value={form.jd_union_app_secret}
                      onChange={(e) => setForm({ ...form, jd_union_app_secret: e.target.value })}
                      placeholder="AppSecret"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">备案网站/APP ID (siteId)</Label>
                    <Input
                      value={form.jd_union_site_id}
                      onChange={(e) => setForm({ ...form, jd_union_site_id: e.target.value })}
                      placeholder="推广管理中的网站ID"
                    />
                  </div>
                  <div className="grid gap-1">
                    <Label className="text-xs">自定义 subUnionId（选填）</Label>
                    <Input
                      value={form.jd_union_sub_union_id}
                      onChange={(e) => setForm({ ...form, jd_union_sub_union_id: e.target.value })}
                      placeholder="需已开通 subUnionId 权限"
                    />
                  </div>
                </div>
              </div>

              <div className="flex flex-col gap-2.5 rounded-lg border border-border bg-muted/15 p-3">
                <div>
                  <strong className="text-sm">自定义万能转链 API（对接青龙返利机器人 / 好单库 / 维易）</strong>
                  <p className="text-xs text-muted-foreground">
                    如果你已有自建返利服务，填入 HTTP POST 接口即可自动把剥壳后的电商链接交由你的接口转链。
                  </p>
                </div>
                <div className="grid gap-2">
                  <Input
                    value={form.custom_rebate_api_url}
                    onChange={(e) => setForm({ ...form, custom_rebate_api_url: e.target.value })}
                    placeholder="https://your-rebate-bot.example.com/api/convert"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      value={form.custom_rebate_api_token}
                      onChange={(e) => setForm({ ...form, custom_rebate_api_token: e.target.value })}
                      placeholder="Bearer Token（选填）"
                    />
                    <Input
                      value={form.custom_rebate_body_template}
                      onChange={(e) => setForm({ ...form, custom_rebate_body_template: e.target.value })}
                      placeholder='JSON模板 如 {"url":"{url}","platform":"{platform}"}'
                    />
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ==================== TAB 3: MANUAL LINK WASHER ==================== */}
          {tab === "washer" && (
            <div className="flex flex-col gap-3">
              <p className="text-xs text-muted-foreground">
                粘贴任意淘宝/天猫链接、淘口令、京东短链 (`u.jd.com`)、拼多多链接，甚至是值得买/线报酷/线报屋整段线报文案，一键剥离别人的推广尾巴并洗成你自己的返利链接：
              </p>
              <div className="flex gap-2">
                <Input
                  value={washInput}
                  onChange={(e) => setWashInput(e.target.value)}
                  placeholder="粘贴商品链接、淘口令或值得买/线报酷链接..."
                />
                <Button
                  type="button"
                  disabled={convertMut.isPending}
                  onClick={handleManualWash}
                >
                  <Wand2 size={15} /> {convertMut.isPending ? "洗链中..." : "一键转我返利"}
                </Button>
              </div>

              {washResult && (
                <div className="flex flex-col gap-2.5 rounded-lg border border-border bg-muted/20 p-3.5 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={washResult.converted ? "success" : "secondary"}>
                      {washResult.converted ? `✅ 已转返利 (${washResult.provider})` : "已剥壳还原"}
                    </Badge>
                    {washResult.platform && (
                      <Badge variant="outline">平台: {washResult.platform.toUpperCase()}</Badge>
                    )}
                    {washResult.commission_amount && (
                      <span className="font-semibold text-emerald-500">
                        预估返利: ¥{washResult.commission_amount}
                      </span>
                    )}
                    {washResult.commission_rate && (
                      <span className="text-muted-foreground">
                        佣金率: {washResult.commission_rate}%
                      </span>
                    )}
                  </div>

                  <p className="text-muted-foreground">{washResult.message}</p>

                  {washResult.final_url && (
                    <div className="flex items-center justify-between gap-2 rounded border border-border bg-background px-2.5 py-2">
                      <span className="truncate font-mono">{washResult.final_url}</span>
                      <div className="flex shrink-0 gap-1.5">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-7 px-2 text-xs"
                          onClick={() => copyText(washResult.final_url, washResult.rebate_url ? "推广链接" : "商品链接")}
                        >
                          <Copy size={12} /> 复制
                        </Button>
                        {washResult.final_url.startsWith("http") && (
                          <a
                            href={washResult.final_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex h-7 items-center gap-1 rounded-md bg-primary px-2.5 text-xs font-medium text-primary-foreground"
                          >
                            {washResult.rebate_url ? "返利直达" : "打开链接"} <ExternalLink size={12} />
                          </a>
                        )}
                      </div>
                    </div>
                  )}

                  {washResult.tpwd && (
                    <div className="flex items-center justify-between gap-2 rounded border border-amber-500/30 bg-amber-500/5 px-2.5 py-2">
                      <span className="truncate font-mono font-medium">专属淘口令: {washResult.tpwd}</span>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        className="h-7 px-2 text-xs"
                        onClick={() => copyText(washResult.tpwd, "专属淘口令")}
                      >
                        <Copy size={12} /> 复制口令
                      </Button>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ==================== 诊断结果报告面板 ==================== */}
          {diagReport && tab !== "washer" && (
            <div className="flex flex-col gap-2 rounded-lg border border-border bg-muted/15 p-3">
              <div className={`rounded-md border px-3 py-2 text-xs font-medium ${bannerStyle}`}>
                {diagReport.summary}
              </div>
              <div className="flex max-h-[180px] flex-col gap-1.5 overflow-y-auto pr-1">
                {(diagReport.checks || []).map((item) => (
                  <div
                    key={item.id}
                    className="flex items-start gap-2 rounded-md border border-border/70 bg-background/70 px-2.5 py-2 text-xs"
                  >
                    <StatusIcon status={item.status} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <strong className="text-foreground">{item.name}</strong>
                        <Badge variant="outline" className="px-1 py-0 text-[10px]">
                          {item.category === "live" ? "在线实测" : "格式校验"}
                        </Badge>
                      </div>
                      <p className="mt-0.5 text-muted-foreground break-all">{item.message}</p>
                      {item.sample_url && (
                        <a
                          href={item.sample_url}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-1 inline-flex items-center gap-1 font-mono text-[11px] text-primary underline"
                        >
                          查看实测生成的返利链接 <ExternalLink size={11} />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <DialogFooter className="mt-1 flex-wrap gap-2">
            {tab !== "washer" && (
              <Button
                type="button"
                variant="secondary"
                disabled={checkMut.isPending}
                onClick={handleDiagnose}
                className="mr-auto"
              >
                <Stethoscope size={15} />
                {checkMut.isPending ? "正在实测接口..." : "一键检测配置是否正确"}
              </Button>
            )}
            <Button type="button" variant="outline" onClick={onClose}>关闭</Button>
            <Button type="submit" disabled={updateMut.isPending}>
              {updateMut.isPending ? "保存中..." : "保存返利配置"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
