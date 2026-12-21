"use client";

import React, { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

type Theme = "dark" | "light";

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const [theme, setTheme] = useState<Theme>("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    const isDark = document.documentElement.classList.contains("dark");
    setTheme(isDark ? "dark" : "light");
  }, []);

  const toggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    if (next === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
    try {
      localStorage.setItem("mailsquish-theme", next);
    } catch {
      // Ignore storage errors
    }
  };

  if (compact) {
    return (
      <button
        type="button"
        onClick={toggle}
        aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
        title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border-hairline bg-surface text-fg-secondary hover:border-border-hover hover:text-fg transition-colors cursor-pointer"
      >
        {mounted && theme === "light" ? (
          <Moon className="h-4 w-4" />
        ) : (
          <Sun className="h-4 w-4" />
        )}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      className="flex w-full items-center justify-between rounded-lg border border-border-hairline bg-canvas/60 px-2.5 py-1.5 text-xs font-medium text-fg-secondary hover:border-border-hover hover:text-fg transition-colors cursor-pointer"
    >
      <span className="flex items-center gap-2">
        {mounted && theme === "light" ? (
          <Sun className="h-3.5 w-3.5" />
        ) : (
          <Moon className="h-3.5 w-3.5" />
        )}
        <span>{mounted && theme === "light" ? "Light Mode" : "Dark Mode"}</span>
      </span>
      <span className="font-mono text-[10px] text-fg-muted">
        {mounted && theme === "light" ? "PORCELAIN" : "OBSIDIAN"}
      </span>
    </button>
  );
}
