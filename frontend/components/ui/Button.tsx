"use client";

import React from "react";
import { Loader2 } from "lucide-react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "danger"
  | "indigo";
export type ButtonSize = "sm" | "md" | "lg" | "icon";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-gradient-to-b from-[#6C65FF] to-[#5B52F5] text-white border border-[#5147F5]/60 shadow-[inset_0_1px_0_rgba(255,255,255,0.22),0_4px_12px_-3px_rgba(99,91,255,0.42)] hover:from-[#5F58F7] hover:to-[#4D44E8] dark:from-[#7F78FF] dark:to-[#655CFF]",
  secondary:
    "bg-surface text-fg border border-border-hairline hover:bg-elevated hover:border-border-hover shadow-[0_1px_2px_rgba(15,23,42,0.03)]",
  ghost:
    "bg-transparent text-fg-secondary border border-transparent hover:bg-elevated hover:text-fg",
  danger:
    "bg-[#F43F5E]/10 text-[#E11D48] dark:text-[#FB7185] border border-[#F43F5E]/25 hover:bg-[#F43F5E]/18",
  indigo:
    "bg-[#635BFF]/10 text-[#5147F5] dark:text-[#A5B4FC] border border-[#635BFF]/22 hover:bg-[#635BFF]/18",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs rounded-lg gap-1.5",
  md: "h-9 px-3.5 text-sm rounded-lg gap-2",
  lg: "h-10 px-4.5 text-sm rounded-lg gap-2",
  icon: "h-8 w-8 rounded-lg justify-center",
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      variant = "secondary",
      size = "md",
      loading = false,
      disabled,
      className = "",
      type = "button",
      children,
      ...rest
    },
    ref
  ) {
    const isDisabled = disabled || loading;
    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        className={`inline-flex items-center justify-center font-medium tracking-[-0.01em] whitespace-nowrap select-none cursor-pointer transition-all duration-150 ease-out active:scale-[0.98] focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 disabled:opacity-50 disabled:cursor-not-allowed disabled:active:scale-100 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
        {...rest}
      >
        {loading ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
        ) : null}
        {children}
      </button>
    );
  }
);
