"use client";

import React from "react";
import { motion } from "motion/react";

export interface BouncyCardProps {
  children: React.ReactNode;
  className?: string;
  delay?: number;
  hoverLift?: boolean;
}

export function BouncyCard({
  children,
  className = "",
  delay = 0,
  hoverLift = true,
}: BouncyCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 18, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{
        type: "spring",
        stiffness: 340,
        damping: 22,
        mass: 0.85,
        delay,
      }}
      whileHover={
        hoverLift
          ? {
              y: -3,
              scale: 1.01,
              transition: {
                type: "spring",
                stiffness: 420,
                damping: 16,
                mass: 0.75,
              },
            }
          : undefined
      }
      className={`jelly-card rounded-3xl p-5 md:p-6 ${className}`}
    >
      {children}
    </motion.div>
  );
}
