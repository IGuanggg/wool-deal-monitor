import React, { useState } from "react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { usePresets, useImportPresets } from "@/helpers/api";
import { Check, Download, Layers, Plus } from "lucide-react";
import { toast } from "sonner";

export default function PresetLibraryModal({ onClose, onImported }) {
  const { data, isLoading } = usePresets();
  const importMut = useImportPresets();
  const categories = data?.categories || [];
  const presets = data?.presets || [];
  const existingNames = new Set(data?.existing_names || []);

  const [activeCat, setActiveCat] = useState("baby_trial");

  const visiblePresets = presets.filter((p) => p.category === activeCat);
  const currentCatObj = categories.find((c) => c.id === activeCat);

  async function handleImportOne(presetKey) {
    try {
      const res = await importMut.mutateAsync({ preset_keys: [presetKey] });
      toast.success(res.message || "已导入方案");
      if (res.data?.created_ids?.length && onImported) {
        onImported(res.data.created_ids[0]);
      }
    } catch (e) {
      toast.error(`导入失败：${e.message}`);
    }
  }

  async function handleImportCategory(catId) {
    try {
      const res = await importMut.mutateAsync({ category: catId });
      toast.success(res.message || "分类方案导入完成");
      if (res.data?.created_ids?.length && onImported) {
        onImported(res.data.created_ids[0]);
      }
    } catch (e) {
      toast.error(`导入失败：${e.message}`);
    }
  }

  return (
    <Dialog open onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Layers size={18} className="text-primary" />
            内置多品类监控模板库
          </DialogTitle>
          <DialogDescription>
            除母婴试用装外，已预置母婴正装囤货、日百家清抽纸、牛奶生鲜、数码母婴家电等规则库，一键导入后也可自由增删关键词与价格区间。
          </DialogDescription>
        </DialogHeader>

        {/* Category Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {categories.map((cat) => {
            const active = cat.id === activeCat;
            return (
              <Button
                key={cat.id}
                type="button"
                size="sm"
                variant={active ? "default" : "outline"}
                onClick={() => setActiveCat(cat.id)}
              >
                {cat.name}
              </Button>
            );
          })}
        </div>

        {currentCatObj && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
            <span>{currentCatObj.description}</span>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={importMut.isPending}
              onClick={() => handleImportCategory(activeCat)}
            >
              <Download size={14} /> 导入当前分类全部方案
            </Button>
          </div>
        )}

        {/* Preset Cards */}
        <div className="flex max-h-[420px] flex-col gap-3 overflow-y-auto pr-1">
          {isLoading && <p className="py-8 text-center text-sm text-muted-foreground">加载模板库中...</p>}
          {visiblePresets.map((preset) => {
            const added = existingNames.has(preset.name);
            return (
              <div
                key={preset.key}
                className="flex flex-col gap-2.5 rounded-lg border border-border bg-muted/15 p-4 transition-colors hover:bg-muted/30"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <strong className="text-base">{preset.name}</strong>
                      <Badge variant="secondary" className="text-xs">{preset.refresh_interval}s 轮询</Badge>
                      {added && (
                        <Badge variant="success" className="gap-1 text-xs">
                          <Check size={12} /> 已添加
                        </Badge>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">{preset.description}</p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant={added ? "outline" : "default"}
                    disabled={added || importMut.isPending}
                    onClick={() => handleImportOne(preset.key)}
                  >
                    {added ? "已在列表中" : <><Plus size={14} /> 一键启用</>}
                  </Button>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {(preset.keywords || []).map((kw, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1 rounded-md border border-border bg-background/80 px-2 py-0.5 text-xs"
                    >
                      <span className="font-medium">{kw.keyword}</span>
                      <span className="text-rose-400">
                        ¥{kw.price_min}~{kw.price_max}
                      </span>
                    </span>
                  ))}
                </div>
              </div>
            );
          })}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>关闭</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
