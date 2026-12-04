import React, { useState } from "react";
import { ArrowRight, Eye, EyeOff, KeyRound, Moon, Radar, ShieldCheck, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { useLogin } from "@/helpers/api";
import { toast } from "sonner";

export default function LockScreen({ theme, onToggleTheme, onUnlocked }) {
  const [password, setPassword] = useState("");
  const [showPwd, setShowPwd] = useState(false);
  const loginMut = useLogin();

  async function handleSubmit(e) {
    e.preventDefault();
    const pwd = password.trim();
    if (!pwd) {
      toast.warning("请输入访问密码");
      return;
    }
    try {
      const res = await loginMut.mutateAsync(pwd);
      toast.success("欢迎回来，面板已解锁");
      if (onUnlocked) onUnlocked(res.data);
    } catch (err) {
      toast.error(err.message || "密码错误");
    }
  }

  return (
    <div className="bg-dot-grid relative flex min-h-screen w-full items-center justify-center overflow-hidden bg-background p-4">
      {/* Subtle architectural ambient wash */}
      <div className="pointer-events-none absolute -left-32 -top-32 h-[420px] w-[420px] rounded-full bg-primary/15 blur-[110px]" />
      <div className="pointer-events-none absolute -bottom-32 -right-32 h-[420px] w-[420px] rounded-full bg-emerald-500/12 blur-[110px]" />

      <div className="absolute right-5 top-5 z-20">
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={onToggleTheme}
          title="切换主题"
          className="rounded-full"
        >
          {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
        </Button>
      </div>

      <Card className="relative z-10 w-full max-w-[420px] overflow-hidden rounded-2xl border-border/80 bg-card/88 shadow-[0_28px_80px_-20px_rgba(0,0,0,0.45)] backdrop-blur-xl">
        <div className="h-[2px] w-full bg-gradient-to-r from-transparent via-primary/70 to-emerald-400/70" />
        <CardContent className="flex flex-col gap-6 p-8">
          <div className="flex flex-col items-center gap-3.5 text-center">
            <div className="relative flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary via-blue-500 to-emerald-500 text-white shadow-[0_12px_30px_-8px_rgba(59,130,246,0.55)] ring-1 ring-white/20">
              <Radar size={26} />
            </div>
            <div className="space-y-1">
              <h1 className="text-xl font-semibold tracking-tight">好价 & 羊毛线报雷达</h1>
              <p className="text-xs text-muted-foreground">
                个人私有监控控制台 · 单密码安全门禁
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-3.5">
            <div className="relative">
              <KeyRound
                size={15}
                className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                autoFocus
                type={showPwd ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="输入访问密码..."
                className="h-11 rounded-xl border-border/80 bg-background/70 pl-10 pr-10 text-sm transition-colors focus-visible:bg-background"
              />
              <button
                type="button"
                onClick={() => setShowPwd((v) => !v)}
                className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted-foreground transition-colors hover:text-foreground"
                tabIndex={-1}
              >
                {showPwd ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>

            <Button
              type="submit"
              size="lg"
              className="h-11 w-full rounded-xl font-medium shadow-[0_8px_24px_-8px_hsl(var(--primary)/0.65)]"
              disabled={loginMut.isPending}
            >
              {loginMut.isPending ? "验证解锁中..." : (
                <>
                  <span>解锁进入控制台</span>
                  <ArrowRight size={15} />
                </>
              )}
            </Button>
          </form>

          <div className="flex items-start gap-2.5 rounded-xl border border-border/60 bg-muted/35 p-3.5 text-xs leading-relaxed text-muted-foreground">
            <ShieldCheck size={15} className="mt-0.5 shrink-0 text-emerald-500" />
            <span>
              首次部署默认密码为{" "}
              <code className="rounded-md border border-border/60 bg-background/80 px-1.5 py-0.5 font-mono text-[11px] font-medium text-foreground">
                adminadmin
              </code>
              ，进入后可在「备份与密码」中随时修改，升级镜像数据零丢失。
            </span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
