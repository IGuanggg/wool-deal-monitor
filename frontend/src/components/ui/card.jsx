import * as React from "react";
import { cn } from "@/helpers/utils";

const Card = React.forwardRef(({ className, ...props }, ref) => (
  React.createElement("div", {
    ref,
    className: cn(
      "rounded-xl border border-border/80 bg-card/90 text-card-foreground shadow-[0_1px_2px_rgba(0,0,0,0.03),0_10px_28px_-16px_rgba(0,0,0,0.28)] backdrop-blur-sm transition-colors",
      className
    ),
    ...props,
  })
));
Card.displayName = "Card";

const CardHeader = React.forwardRef(({ className, ...props }, ref) => (
  React.createElement("div", { ref, className: cn("flex flex-col space-y-1.5 p-5", className), ...props })
));
CardHeader.displayName = "CardHeader";

const CardTitle = React.forwardRef(({ className, ...props }, ref) => (
  React.createElement("h3", { ref, className: cn("text-lg font-semibold leading-none tracking-tight", className), ...props })
));
CardTitle.displayName = "CardTitle";

const CardDescription = React.forwardRef(({ className, ...props }, ref) => (
  React.createElement("p", { ref, className: cn("text-xs text-muted-foreground leading-relaxed", className), ...props })
));
CardDescription.displayName = "CardDescription";

const CardContent = React.forwardRef(({ className, ...props }, ref) => (
  React.createElement("div", { ref, className: cn("p-5 pt-0", className), ...props })
));
CardContent.displayName = "CardContent";

const CardFooter = React.forwardRef(({ className, ...props }, ref) => (
  React.createElement("div", { ref, className: cn("flex items-center p-5 pt-0", className), ...props })
));
CardFooter.displayName = "CardFooter";

export { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter };
