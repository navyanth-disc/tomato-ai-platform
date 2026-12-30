/**
 * [ZONE: frontend | LAYER: logic] frontend/logic/ui.tsx
 * Role: Reusable shadcn/ui-style Card, Badge, and Button primitives with Tailwind merge.
 * Pre-Flow (Upstream): Imported by frontend/logic/AdminDashboard.tsx.
 * Functional Flow (This File): Provides styled, accessible React UI primitives with CVA variant classes.
 * Post-Flow (Downstream): Rendered DOM elements inside AdminDashboard.
 */
import { cva, type VariantProps } from "class-variance-authority";
import { clsx, type ClassValue } from "clsx";
import type { ButtonHTMLAttributes, HTMLAttributes } from "react";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("rounded-xl border border-slate-800 bg-slate-900/80 text-slate-100 shadow-sm", className)}
      {...props}
    />
  );
}

const badgeVariants = cva(
  "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold transition-colors",
  {
    variants: {
      variant: {
        default: "bg-indigo-500/20 text-indigo-300 border border-indigo-500/30",
        success: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
        warning: "bg-amber-500/20 text-amber-300 border border-amber-500/30",
        danger: "bg-rose-500/20 text-rose-300 border border-rose-500/30",
      },
    },
    defaultVariants: { variant: "default" },
  }
);

export function Badge({
  className,
  variant,
  ...props
}: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

const buttonVariants = cva(
  "inline-flex items-center justify-center rounded-lg text-xs font-semibold transition-colors focus:outline-none disabled:opacity-50 px-3.5 py-2 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-indigo-600 text-white hover:bg-indigo-500",
        secondary: "bg-slate-800 text-slate-200 border border-slate-700 hover:bg-slate-700",
        success: "bg-emerald-600 text-white hover:bg-emerald-500",
      },
    },
    defaultVariants: { variant: "primary" },
  }
);

export function Button({
  className,
  variant,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof buttonVariants>) {
  return <button className={cn(buttonVariants({ variant }), className)} {...props} />;
}

