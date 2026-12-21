import React from "react";

export type BadgeVariant =
  | "urgent"
  | "interesting"
  | "healthy"
  | "uncertain"
  | "neutral"
  | "indigo";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  urgent:
    "bg-[#F43F5E]/10 text-[#E11D48] dark:bg-[#F43F5E]/15 dark:text-[#FB7185] border-[#F43F5E]/25",
  interesting:
    "bg-[#635BFF]/10 text-[#5147F5] dark:bg-[#7A73FF]/16 dark:text-[#A5B4FC] border-[#635BFF]/22",
  healthy:
    "bg-[#10B981]/10 text-[#047857] dark:bg-[#10B981]/15 dark:text-[#34D399] border-[#10B981]/25",
  uncertain:
    "bg-[#F59E0B]/10 text-[#B45309] dark:bg-[#F59E0B]/15 dark:text-[#FBBF24] border-[#F59E0B]/25",
  neutral:
    "bg-[#F1F5F9] text-[#475569] dark:bg-elevated dark:text-[#94A3B8] border-border-hairline",
  indigo:
    "bg-[#635BFF]/10 text-[#5147F5] dark:bg-[#7A73FF]/16 dark:text-[#A5B4FC] border-[#635BFF]/22",
};

const DOT_CLASSES: Record<BadgeVariant, string> = {
  urgent: "bg-[#F43F5E]",
  interesting: "bg-[#635BFF] dark:bg-[#818CF8]",
  healthy: "bg-[#10B981]",
  uncertain: "bg-[#F59E0B]",
  neutral: "bg-[#94A3B8]",
  indigo: "bg-[#635BFF] dark:bg-[#818CF8]",
};

export interface BadgeProps {
  variant?: BadgeVariant;
  dot?: boolean;
  pulse?: boolean;
  mono?: boolean;
  pill?: boolean;
  className?: string;
  children: React.ReactNode;
}

export function Badge({
  variant = "neutral",
  dot = false,
  pulse = false,
  mono = false,
  pill = false,
  className = "",
  children,
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 border px-2 py-0.5 text-[11px] font-medium leading-4 whitespace-nowrap tabular-nums ${
        pill ? "rounded-full" : "rounded-md"
      } ${mono ? "font-mono uppercase tracking-[0.03em]" : ""} ${
        VARIANT_CLASSES[variant]
      } ${className}`}
    >
      {dot ? (
        <span className="relative flex h-1.5 w-1.5 shrink-0">
          {pulse ? (
            <span
              className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${DOT_CLASSES[variant]}`}
            />
          ) : null}
          <span
            className={`relative inline-flex h-1.5 w-1.5 rounded-full ${DOT_CLASSES[variant]}`}
          />
        </span>
      ) : null}
      {children}
    </span>
  );
}
