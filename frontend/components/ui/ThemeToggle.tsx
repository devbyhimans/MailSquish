"use client";

import React, { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

type Theme = "light" | "dark";

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const [theme, setTheme] = useState<Theme>("light");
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
        {mounted && theme === "dark" ? (
          <Sun className="h-4 w-4" />
        ) : (
          <Moon className="h-4 w-4" />
        )}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
      className="flex w-full items-center justify-between rounded-lg border border-border-hairline bg-canvas/80 px-2.5 py-1.5 text-xs font-medium text-fg-secondary hover:border-border-hover hover:text-fg transition-colors cursor-pointer"
    >
      <span className="flex items-center gap-2">
        {mounted && theme === "dark" ? (
          <Moon className="h-3.5 w-3.5 text-[#7A73FF]" />
        ) : (
          <Sun className="h-3.5 w-3.5 text-[#F59E0B]" />
        )}
        <span>{mounted && theme === "dark" ? "Dark Mode" : "Light Mode"}</span>
      </span>
      <span
        className={`h-2 w-2 rounded-full transition-colors ${
          mounted && theme === "dark" ? "bg-[#7A73FF]" : "bg-[#635BFF]"
        }`}
        aria-hidden="true"
      />
    </button>
  );
}
