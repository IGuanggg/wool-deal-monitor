import React, { useState } from "react";
import { Eye, EyeOff, KeyRound, Moon, ShieldCheck, Sparkles, Sun } from "lucide-react";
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
    <div className="relative flex min-h-screen w-full items-center justify-center overflow-hidden bg-background p-4">
      {/* Ambient decorative background */}
      <div className="pointer-events-none absolute -left-24 -top-24 h-80 w-80 rounded-full bg-primary/15 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 -right-24 h-96 w-96 rounded-full bg-emerald-500/15 blur-3xl" />

      <div className="absolute right-4 top-4">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={onToggleTheme}
          title="切换主题"
        >
          {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
        </Button>
      </div>

      <Card className="relative z-10 w-full max-w-md border-border/80 bg-card/90 shadow-2xl backdrop-blur-md">
        <CardContent className="flex flex-col gap-6 p-8">
          <div className="flex flex-col items-center gap-3 text-center">
            <div className="flex size-16 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-emerald-500 text-white shadow-lg">
              <Sparkles size={30} />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">好价 & 羊毛线报雷达</h1>
              <p className="mt-1 text-xs text-muted-foreground">
                个人私有控制台 · 无需账号，输入访问密码即可进入
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="relative">
              <KeyRound
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                autoFocus
                type={showPwd ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="输入访问密码..."
                className="h-11 pl-9 pr-10 text-base"
              />
              <button
                type="button"
                onClick={() => setShowPwd((v) => !v)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                tabIndex={-1}
              >
                {showPwd ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>

            <Button type="submit" size="lg" className="w-full font-semibold" disabled={loginMut.isPending}>
              {loginMut.isPending ? "验证解锁中..." : "解锁进入面板"}
            </Button>
          </form>

          <div className="flex items-start gap-2 rounded-lg border border-border/60 bg-muted/30 p-3 text-xs text-muted-foreground">
            <ShieldCheck size={16} className="mt-0.5 shrink-0 text-emerald-500" />
            <span>
              首次部署默认密码为 <code className="rounded bg-muted px-1 py-0.5 font-mono text-foreground">adminadmin</code>。进入后可在右上角「备份与安全」修改密码，所有数据均持久化在挂载卷中，容器升级不丢失。
            </span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
