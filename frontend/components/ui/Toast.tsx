"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { AlertCircle, CheckCircle2, Info, Undo2, X } from "lucide-react";

export type ToastTone = "success" | "error" | "info";

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  tone?: ToastTone;
  actionLabel?: string;
  onAction?: () => void | Promise<void>;
}

interface ToastContextValue {
  push: (toast: Omit<ToastItem, "id">) => void;
  dismiss: (id: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within ToastProvider");
  }
  return ctx;
}

const ICON_MAP: Record<ToastTone, React.ReactNode> = {
  success: <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0" />,
  error: <AlertCircle className="h-4 w-4 text-[#F43F5E] shrink-0" />,
  info: <Info className="h-4 w-4 text-[#818CF8] shrink-0" />,
};

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const push = useCallback(
    (toast: Omit<ToastItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      setItems((prev) => [...prev.slice(-3), { ...toast, id }]);
      const duration = toast.onAction ? 6000 : 3600;
      setTimeout(() => {
        dismiss(id);
      }, duration);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ push, dismiss }}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        <AnimatePresence>
          {items.map((item) => {
            const tone = item.tone ?? "info";
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, y: 12, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.98 }}
                transition={{ duration: 0.16, ease: "easeOut" }}
                className="pointer-events-auto flex items-start gap-2.5 rounded-xl border border-border-hairline bg-elevated px-3.5 py-3 shadow-lg"
              >
                <span className="mt-0.5">{ICON_MAP[tone]}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold text-fg">{item.title}</p>
                  {item.description ? (
                    <p className="mt-0.5 text-xs text-fg-secondary truncate">
                      {item.description}
                    </p>
                  ) : null}
                  {item.onAction && item.actionLabel ? (
                    <button
                      type="button"
                      onClick={() => {
                        const fn = item.onAction;
                        dismiss(item.id);
                        void fn?.();
                      }}
                      className="mt-1.5 inline-flex items-center gap-1 rounded-md border border-border-hairline bg-surface px-2 py-0.5 text-[11px] font-medium text-fg hover:border-border-hover cursor-pointer"
                    >
                      <Undo2 className="h-3 w-3" />
                      {item.actionLabel}
                    </button>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => dismiss(item.id)}
                  aria-label="Dismiss notification"
                  className="text-fg-muted hover:text-fg transition-colors cursor-pointer"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}
