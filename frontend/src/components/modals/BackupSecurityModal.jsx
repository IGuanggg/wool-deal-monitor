import React, { useState, useRef } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "@/components/ui/select";
import {
  fetchExportBackupJson,
  useImportBackupJson,
  useSnapshots,
  useCreateSnapshot,
  useRestoreSnapshot,
  getSnapshotDownloadUrl,
  useChangePassword,
} from "@/helpers/api";
import {
  Database, Download, FileJson, HardDriveDownload, KeyRound,
  Plus, RotateCcw, ShieldCheck, Upload,
} from "lucide-react";
import { toast } from "sonner";

function formatBytes(bytes = 0) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function BackupSecurityModal({
  initialTab = "backup",
  usingDefaultPassword = false,
  onClose,
}) {
  const [tab, setTab] = useState(initialTab);
  const [importMode, setImportMode] = useState("merge");
  const fileInputRef = useRef(null);

  const { data: snapshots = [], isLoading: snapsLoading } = useSnapshots();
  const createSnapMut = useCreateSnapshot();
  const restoreSnapMut = useRestoreSnapshot();
  const importJsonMut = useImportBackupJson();
  const changePwdMut = useChangePassword();

  const [pwdForm, setPwdForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });

  async function handleExportJson() {
    try {
      const bundle = await fetchExportBackupJson();
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const dateTag = new Date().toISOString().slice(0, 10).replace(/-/g, "");
      a.href = url;
      a.download = `wool-monitor-backup-${dateTag}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast.success("配置备份包已导出下载");
    } catch (err) {
      toast.error(`导出失败：${err.message}`);
    }
  }

  async function handleImportFileChange(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    if (
      importMode === "replace" &&
      !window.confirm("选择「全量覆盖」会清空当前方案并以备份包为准（系统会自动先存一份数据库快照），确定继续吗？")
    ) {
      return;
    }

    try {
      const text = await file.text();
      const bundle = JSON.parse(text);
      const res = await importJsonMut.mutateAsync({ bundle, mode: importMode });
      toast.success(res.message || "配置导入成功");
    } catch (err) {
      toast.error(`导入失败：${err.message}`);
    }
  }

  async function handleCreateSnap() {
    try {
      const res = await createSnapMut.mutateAsync();
      toast.success(res.message || "已生成数据库快照");
    } catch (err) {
      toast.error(`创建快照失败：${err.message}`);
    }
  }

  async function handleRestoreSnap(filename) {
    if (!window.confirm(`确定回滚恢复到快照 ${filename} 吗？（恢复前会自动备份当前状态，且不会重置当前访问密码）`)) {
      return;
    }
    try {
      const res = await restoreSnapMut.mutateAsync(filename);
      toast.success(res.message || "快照恢复成功");
    } catch (err) {
      toast.error(`恢复失败：${err.message}`);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    if (pwdForm.new_password.trim().length < 4) {
      return toast.warning("新密码至少需要 4 个字符");
    }
    if (pwdForm.new_password !== pwdForm.confirm_password) {
      return toast.warning("两次输入的新密码不一致");
    }
    try {
      const res = await changePwdMut.mutateAsync({
        current_password: pwdForm.current_password,
        new_password: pwdForm.new_password.trim(),
      });
      toast.success(res.message || "访问密码已修改");
      setPwdForm({ current_password: "", new_password: "", confirm_password: "" });
    } catch (err) {
      toast.error(`修改失败：${err.message}`);
    }
  }

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShieldCheck size={18} className="text-emerald-500" />
            数据防丢备份 & 访问密码设置
          </DialogTitle>
          <DialogDescription>
            支持配置迁移导出导入、SQLite 在线热备回滚及个人访问密码管理，容器拉取新镜像升级时数据零丢失。
          </DialogDescription>
        </DialogHeader>

        {/* Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          <Button
            type="button"
            size="sm"
            variant={tab === "backup" ? "default" : "outline"}
            onClick={() => setTab("backup")}
          >
            <FileJson size={14} /> 配置导入导出
          </Button>
          <Button
            type="button"
            size="sm"
            variant={tab === "snapshots" ? "default" : "outline"}
            onClick={() => setTab("snapshots")}
          >
            <Database size={14} /> 数据库自动热备 ({snapshots.length})
          </Button>
          <Button
            type="button"
            size="sm"
            variant={tab === "password" ? "default" : "outline"}
            onClick={() => setTab("password")}
          >
            <KeyRound size={14} /> 访问密码
            {usingDefaultPassword && (
              <Badge variant="warning" className="ml-1 px-1 py-0 text-[10px]">默认</Badge>
            )}
          </Button>
        </div>

        {/* ==================== TAB 1: JSON EXPORT / IMPORT ==================== */}
        {tab === "backup" && (
          <div className="flex flex-col gap-4">
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3.5 text-xs leading-relaxed text-muted-foreground">
              <strong className="text-foreground">🛡️ 三重防丢机制已默认生效：</strong>
              <ol className="mt-1 list-inside list-decimal space-y-0.5">
                <li>数据库、推送密钥和自定义密码全部保存在宿主机挂载目录 <code className="text-foreground">./data:/app/data</code> 中，执行 <code className="text-foreground">docker compose pull &amp;&amp; docker compose up -d</code> 升级新版本不会丢失任何数据。</li>
                <li>每次容器重启或升级表结构前，自动在 <code className="text-foreground">/app/data/backups/</code> 生成在线原子快照；容器停机时自动执行 WAL 完整落盘。</li>
                <li>跨服务器搬家或重装 NAS 时，使用下方 JSON 一键导出导入即可秒级还原全部方案与推送通道。</li>
              </ol>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="flex flex-col justify-between gap-3 rounded-lg border border-border bg-muted/20 p-4">
                <div>
                  <strong className="text-sm">导出全量配置备份 (JSON)</strong>
                  <p className="mt-1 text-xs text-muted-foreground">
                    打包导出所有监控方案、关键词价格规则及 Bark/钉钉/公众号/小程序推送配置。
                  </p>
                </div>
                <Button type="button" onClick={handleExportJson} className="w-full">
                  <Download size={15} /> 下载 JSON 备份包
                </Button>
              </div>

              <div className="flex flex-col justify-between gap-3 rounded-lg border border-border bg-muted/20 p-4">
                <div className="grid gap-2">
                  <strong className="text-sm">从 JSON 备份包恢复</strong>
                  <Select value={importMode} onValueChange={setImportMode}>
                    <SelectTrigger className="h-8 text-xs"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="merge">无损合并（保留现有数据并补充缺失项）</SelectItem>
                      <SelectItem value="replace">全量覆盖（清空现有方案并完全按备份还原）</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".json,application/json"
                  className="hidden"
                  onChange={handleImportFileChange}
                />
                <Button
                  type="button"
                  variant="secondary"
                  disabled={importJsonMut.isPending}
                  onClick={() => fileInputRef.current?.click()}
                  className="w-full"
                >
                  <Upload size={15} /> {importJsonMut.isPending ? "导入恢复中..." : "选择 JSON 文件导入"}
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* ==================== TAB 2: SQLITE SNAPSHOTS ==================== */}
        {tab === "snapshots" && (
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs text-muted-foreground">
                包含每次容器启动自动备份 (<code className="text-foreground">startup</code>) 与手动创建的完整 SQLite 数据库快照（含历史抓取记录）。
              </span>
              <Button
                type="button"
                size="sm"
                onClick={handleCreateSnap}
                disabled={createSnapMut.isPending}
              >
                <Plus size={14} /> {createSnapMut.isPending ? "备份中..." : "立即创建快照"}
              </Button>
            </div>

            <div className="flex max-h-[320px] flex-col gap-2 overflow-y-auto pr-1">
              {snapsLoading && (
                <p className="py-6 text-center text-xs text-muted-foreground">加载快照列表中...</p>
              )}
              {!snapsLoading && snapshots.length === 0 && (
                <p className="py-6 text-center text-xs text-muted-foreground">
                  暂无历史快照，点击右上角「立即创建快照」可马上生成一份完整数据库备份。
                </p>
              )}
              {snapshots.map((snap) => (
                <div
                  key={snap.filename}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/20 px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="truncate font-mono text-xs font-medium">{snap.filename}</div>
                    <div className="text-[11px] text-muted-foreground">
                      {snap.created_at} · {formatBytes(snap.size_bytes)}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <a
                      href={getSnapshotDownloadUrl(snap.filename)}
                      download={snap.filename}
                      className="inline-flex h-7 items-center gap-1 rounded-md border border-input bg-background px-2.5 text-xs font-medium hover:bg-accent"
                    >
                      <HardDriveDownload size={13} /> 下载
                    </a>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-7 px-2.5 text-xs"
                      disabled={restoreSnapMut.isPending}
                      onClick={() => handleRestoreSnap(snap.filename)}
                    >
                      <RotateCcw size={13} /> 恢复此快照
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ==================== TAB 3: SINGLE PASSWORD ==================== */}
        {tab === "password" && (
          <form onSubmit={handleChangePassword} className="flex flex-col gap-3.5">
            <div className="rounded-lg border border-border bg-muted/20 p-3 text-xs text-muted-foreground">
              {usingDefaultPassword ? (
                <span>
                  当前使用的是默认初始密码 <code className="text-foreground">adminadmin</code>。如果你把端口映射到了公网，强烈建议改一个自己的专属密码（密码加密保存在数据库中，容器更新不会重置）。
                </span>
              ) : (
                <span>当前已启用你的自定义访问密码。如日后遗忘密码，可在 Docker 环境变量中临时传入 <code className="text-foreground">FORCE_RESET_PASSWORD=新密码</code> 重启一次容器重置。</span>
              )}
            </div>

            <div className="grid gap-1.5">
              <Label>当前密码</Label>
              <Input
                type="password"
                required
                value={pwdForm.current_password}
                onChange={(e) => setPwdForm({ ...pwdForm, current_password: e.target.value })}
                placeholder="首次修改请输入 adminadmin"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-1.5">
                <Label>新密码（至少 4 位）</Label>
                <Input
                  type="password"
                  required
                  minLength={4}
                  value={pwdForm.new_password}
                  onChange={(e) => setPwdForm({ ...pwdForm, new_password: e.target.value })}
                  placeholder="输入新密码"
                />
              </div>
              <div className="grid gap-1.5">
                <Label>确认新密码</Label>
                <Input
                  type="password"
                  required
                  minLength={4}
                  value={pwdForm.confirm_password}
                  onChange={(e) => setPwdForm({ ...pwdForm, confirm_password: e.target.value })}
                  placeholder="再次输入新密码"
                />
              </div>
            </div>

            <div className="flex justify-end pt-1">
              <Button type="submit" disabled={changePwdMut.isPending}>
                {changePwdMut.isPending ? "更新中..." : "更新访问密码"}
              </Button>
            </div>
          </form>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>关闭</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
