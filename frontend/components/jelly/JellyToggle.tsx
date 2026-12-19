"use client";

import React from "react";
import { motion } from "motion/react";

export interface JellyToggleProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label?: string;
  activeColor?: "mint" | "coral" | "blueberry";
}

const ACTIVE_BG: Record<"mint" | "coral" | "blueberry", string> = {
  mint: "bg-gradient-to-b from-[#5EF2B6] to-[#2EE59D] border-b-[#10A86B]",
  coral: "bg-gradient-to-b from-[#FF8AA3] to-[#FF6B8B] border-b-[#D4325B]",
  blueberry: "bg-gradient-to-b from-[#8A83FF] to-[#6C63FF] border-b-[#3F36CC]",
};

export function JellyToggle({
  checked,
  onChange,
  label,
  activeColor = "mint",
}: JellyToggleProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="inline-flex items-center gap-2.5 cursor-pointer select-none focus:outline-none focus-visible:ring-4 focus-visible:ring-blueberry/30 rounded-full"
    >
      <motion.span
        whileTap={{ scaleX: 1.08, scaleY: 0.9 }}
        transition={{ type: "spring", stiffness: 420, damping: 14, mass: 0.8 }}
        className={`relative flex h-8 w-14 items-center rounded-full border-b-[3px] p-1 transition-colors ${
          checked
            ? ACTIVE_BG[activeColor]
            : "bg-[#EAE6F7] border-b-[#CBC4E6]"
        }`}
        style={{
          boxShadow: "inset 0 2px 4px rgba(255,255,255,0.5)",
        }}
      >
        <motion.span
          layout
          transition={{ type: "spring", stiffness: 460, damping: 18, mass: 0.7 }}
          className={`block h-6 w-6 rounded-full bg-white shadow-md ${
            checked ? "ml-auto" : "mr-auto"
          }`}
        />
      </motion.span>
      {label ? (
        <span className="text-sm font-bold text-plum/90">{label}</span>
      ) : null}
    </button>
  );
}
