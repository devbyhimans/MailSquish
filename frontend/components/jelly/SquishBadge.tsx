"use client";

import React from "react";
import { motion } from "motion/react";

export type BadgeTone =
  | "mint"
  | "coral"
  | "mango"
  | "blueberry"
  | "plum";

const TONE_CLASSES: Record<BadgeTone, string> = {
  mint: "bg-[#E4FBF1] text-[#0A6E47] border-[#2EE59D]/50",
  coral: "bg-[#FFE8EE] text-[#A81D40] border-[#FF6B8B]/50",
  mango: "bg-[#FFF3DC] text-[#8F5200] border-[#FFB84D]/60",
  blueberry: "bg-[#ECEBFF] text-[#352DA8] border-[#6C63FF]/45",
  plum: "bg-[#EFEDF8] text-plum border-plum/15",
};

export interface SquishBadgeProps {
  tone?: BadgeTone;
  pulse?: boolean;
  children: React.ReactNode;
  className?: string;
}

const DOT_CLASSES: Record<BadgeTone, string> = {
  mint: "bg-[#1ED98E]",
  coral: "bg-[#FF6B8B]",
  mango: "bg-[#FFB84D]",
  blueberry: "bg-[#6C63FF]",
  plum: "bg-plum",
};

export function SquishBadge({
  tone = "blueberry",
  pulse = false,
  children,
  className = "",
}: SquishBadgeProps) {
  return (
    <motion.span
      whileHover={{
        scaleX: 1.06,
        scaleY: 0.94,
        transition: { type: "spring", stiffness: 420, damping: 14, mass: 0.8 },
      }}
      className={`inline-flex items-center gap-1.5 rounded-full border-2 px-3 py-1 text-xs font-extrabold tracking-wide whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
    >
      {pulse ? (
        <span className="relative flex h-2.5 w-2.5">
          <span
            className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-75 ${DOT_CLASSES[tone]}`}
          />
          <span
            className={`relative inline-flex h-2.5 w-2.5 rounded-full ${DOT_CLASSES[tone]}`}
          />
        </span>
      ) : null}
      {children}
    </motion.span>
  );
}
