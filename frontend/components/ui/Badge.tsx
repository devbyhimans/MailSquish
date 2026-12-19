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
    "bg-[#F43F5E]/12 text-[#E11D48] dark:text-[#FB7185] border-[#F43F5E]/25",
  interesting:
    "bg-[#6366F1]/12 text-[#4F46E5] dark:text-[#A5B4FC] border-[#6366F1]/25",
  healthy:
    "bg-[#10B981]/12 text-[#059669] dark:text-[#34D399] border-[#10B981]/25",
  uncertain:
    "bg-[#F59E0B]/12 text-[#B45309] dark:text-[#FBBF24] border-[#F59E0B]/25",
  neutral:
    "bg-elevated text-fg-secondary border-border-hairline",
  indigo:
    "bg-[#6366F1]/12 text-[#4F46E5] dark:text-[#818CF8] border-[#6366F1]/25",
};

const DOT_CLASSES: Record<BadgeVariant, string> = {
  urgent: "bg-[#F43F5E]",
  interesting: "bg-[#818CF8]",
  healthy: "bg-[#10B981]",
  uncertain: "bg-[#F59E0B]",
  neutral: "bg-[#A1A1AA]",
  indigo: "bg-[#6366F1]",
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
