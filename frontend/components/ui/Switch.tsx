"use client";

import React from "react";
import { motion } from "motion/react";

export interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label?: string;
  ariaLabel?: string;
  disabled?: boolean;
}

export function Switch({
  checked,
  onChange,
  label,
  ariaLabel,
  disabled = false,
}: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={ariaLabel ?? label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="inline-flex items-center gap-2 cursor-pointer select-none focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 rounded-full disabled:opacity-50 disabled:cursor-not-allowed"
    >
      <span
        className={`relative flex h-5 w-9 shrink-0 items-center rounded-full border p-0.5 transition-colors duration-150 ${
          checked
            ? "bg-[#10B981] border-[#10B981]"
            : "bg-elevated border-border-hairline"
        }`}
      >
        <motion.span
          layout
          transition={{ type: "spring", stiffness: 500, damping: 38 }}
          className={`block h-3.5 w-3.5 rounded-full bg-white shadow-sm ${
            checked ? "ml-auto" : "mr-auto"
          }`}
        />
      </span>
      {label ? (
        <span className="text-xs font-medium text-fg-secondary whitespace-nowrap">
          {label}
        </span>
      ) : null}
    </button>
  );
}
