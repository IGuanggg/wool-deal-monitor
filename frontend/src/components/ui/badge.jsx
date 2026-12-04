import * as React from "react";
import { cva } from "class-variance-authority";
import { cn } from "@/helpers/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium tracking-tight transition-colors focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary/15 text-primary",
        secondary: "border-border/70 bg-secondary/80 text-secondary-foreground",
        destructive: "border-rose-500/25 bg-rose-500/12 text-rose-500 dark:text-rose-400",
        outline: "border-border/80 bg-background/60 text-foreground",
        success: "border-emerald-500/25 bg-emerald-500/12 text-emerald-600 dark:text-emerald-400",
        warning: "border-amber-500/25 bg-amber-500/12 text-amber-600 dark:text-amber-400",
      },
    },
    defaultVariants: { variant: "default" },
  }
);

function Badge({ className, variant, ...props }) {
  return React.createElement("div", { className: cn(badgeVariants({ variant }), className), ...props });
}

export { Badge, badgeVariants };
