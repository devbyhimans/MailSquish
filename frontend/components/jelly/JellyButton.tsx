"use client";

import React from "react";
import { motion, type HTMLMotionProps } from "motion/react";

export type JellyVariant =
  | "coral"
  | "blueberry"
  | "mint"
  | "mango"
  | "cream";

const VARIANT_CLASSES: Record<JellyVariant, string> = {
  coral:
    "bg-gradient-to-b from-[#FF8AA3] to-[#FF557B] border-b-[#D4325B] text-white shadow-[0_8px_20px_-4px_rgba(255,107,139,0.55)]",
  blueberry:
    "bg-gradient-to-b from-[#8A83FF] to-[#5B52F5] border-b-[#3F36CC] text-white shadow-[0_8px_20px_-4px_rgba(108,99,255,0.52)]",
  mint:
    "bg-gradient-to-b from-[#5EF2B6] to-[#1ED98E] border-b-[#0EA86A] text-plum shadow-[0_8px_20px_-4px_rgba(46,229,157,0.50)]",
  mango:
    "bg-gradient-to-b from-[#FFD07A] to-[#FFAD33] border-b-[#D4800B] text-plum shadow-[0_8px_20px_-4px_rgba(255,184,77,0.55)]",
  cream:
    "bg-gradient-to-b from-white to-[#F6F2FF] border-b-[#D9D2F2] text-plum shadow-[0_6px_16px_-6px_rgba(30,27,75,0.2)]",
};

export interface JellyButtonProps
  extends Omit<HTMLMotionProps<"button">, "children"> {
  variant?: JellyVariant;
  size?: "sm" | "md" | "lg";
  children: React.ReactNode;
}

const SIZE_CLASSES: Record<"sm" | "md" | "lg", string> = {
  sm: "px-3.5 py-2 text-sm rounded-2xl border-b-[3px]",
  md: "px-5 py-2.5 text-sm font-bold rounded-3xl border-b-4",
  lg: "px-7 py-3.5 text-base font-extrabold rounded-3xl border-b-[5px]",
};

export function JellyButton({
  variant = "blueberry",
  size = "md",
  className = "",
  disabled,
  children,
  ...rest
}: JellyButtonProps) {
  return (
    <motion.button
      type={rest.type ?? "button"}
      disabled={disabled}
      whileHover={
        disabled
          ? undefined
          : {
              scaleX: [1, 1.07, 0.96, 1.03, 1],
              scaleY: [1, 0.93, 1.05, 0.98, 1],
              transition: {
                duration: 0.45,
                times: [0, 0.25, 0.5, 0.75, 1],
                ease: "easeOut",
              },
            }
      }
      whileTap={
        disabled
          ? undefined
          : {
              scaleX: 1.08,
              scaleY: 0.88,
              y: 3,
              transition: {
                type: "spring",
                stiffness: 420,
                damping: 14,
                mass: 0.8,
              },
            }
      }
      transition={{
        type: "spring",
        stiffness: 420,
        damping: 14,
        mass: 0.8,
      }}
      className={`relative inline-flex items-center justify-center gap-2 font-display font-semibold tracking-tight select-none cursor-pointer transition-opacity focus:outline-none focus-visible:ring-4 focus-visible:ring-blueberry/30 disabled:opacity-50 disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      style={{
        boxShadow:
          "inset 0 3px 6px rgba(255,255,255,0.6), 0 8px 18px -6px rgba(30,27,75,0.25)",
      }}
      {...rest}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-3 top-1 h-2 rounded-full bg-white/40 blur-[1px]"
      />
      <span className="relative z-10 inline-flex items-center gap-2">
        {children}
      </span>
    </motion.button>
  );
}
