"use client";

import React, { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import { Brain, Plus, Save, Trash2, Undo2 } from "lucide-react";
import { BouncyCard, JellyButton, SquishBadge } from "../jelly";
import type { RuleAction, RulePatternType, SenderRule } from "@/lib/types";

const QUICK_TAGS = [
  "Job Interviews",
  "Bank & OTPs",
  "Tech Newsletters",
  "Flight Tickets",
  "Invoice & Receipts",
  "Startup Deals",
];

interface BrainRulesViewProps {
  interests: string;
  rules: SenderRule[];
  onSaveInterests: (text: string) => Promise<void>;
  onAddRule: (payload: {
    pattern: string;
    pattern_type: RulePatternType;
    action: RuleAction;
  }) => Promise<void>;
  onDeleteRule: (rule: SenderRule) => Promise<void>;
}

export function BrainRulesView({
  interests,
  rules,
  onSaveInterests,
  onAddRule,
  onDeleteRule,
}: BrainRulesViewProps) {
  const [prompt, setPrompt] = useState(interests);
  const [saving, setSaving] = useState(false);
  const [savedToast, setSavedToast] = useState(false);

  const [pattern, setPattern] = useState("");
  const [patternType, setPatternType] = useState<RulePatternType>("email");
  const [action, setAction] = useState<RuleAction>("vip");

  const [deletedUndo, setDeletedUndo] = useState<SenderRule | null>(null);

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSaveInterests(prompt);
      setSavedToast(true);
      setTimeout(() => setSavedToast(false), 2000);
    } finally {
      setSaving(false);
    }
  };

  const handleAppendTag = (tag: string) => {
    if (!prompt.toLowerCase().includes(tag.toLowerCase())) {
      setPrompt((prev) => (prev.trim() ? `${prev.trim()}, ${tag}` : tag));
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pattern.trim()) return;
    await onAddRule({ pattern: pattern.trim(), pattern_type: patternType, action });
    setPattern("");
  };

  const handleRemove = async (rule: SenderRule) => {
    await onDeleteRule(rule);
    setDeletedUndo(rule);
    setTimeout(() => {
      setDeletedUndo((cur) => (cur?.id === rule.id ? null : cur));
    }, 5000);
  };

  const handleUndo = async () => {
    if (!deletedUndo) return;
    const r = deletedUndo;
    setDeletedUndo(null);
    await onAddRule({
      pattern: r.pattern,
      pattern_type: r.pattern_type,
      action: r.action,
    });
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      {/* Interest Brain */}
      <BouncyCard className="space-y-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-blueberry/15 text-blueberry">
            <Brain className="h-5 w-5" />
          </span>
          <div>
            <h2 className="font-display text-xl font-bold text-plum">
              What I Care About
            </h2>
            <p className="text-xs font-semibold text-plum/60">
              Plain-English guide fed safely into Stage 2 LLM triage.
            </p>
          </div>
        </div>

        <textarea
          rows={5}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          className="w-full rounded-2xl border-2 border-plum/12 bg-white p-4 text-sm font-semibold text-plum focus:border-blueberry focus:outline-none"
        />

        <div className="space-y-2">
          <span className="text-xs font-extrabold uppercase tracking-wider text-plum/55">
            Quick-add interest tags
          </span>
          <div className="flex flex-wrap gap-2">
            {QUICK_TAGS.map((tag, idx) => (
              <motion.button
                key={tag}
                type="button"
                whileHover={{ scale: 1.06 }}
                whileTap={{ scale: 0.92 }}
                onClick={() => handleAppendTag(tag)}
                className="cursor-pointer"
              >
                <SquishBadge
                  tone={
                    idx % 4 === 0
                      ? "coral"
                      : idx % 4 === 1
                        ? "blueberry"
                        : idx % 4 === 2
                          ? "mint"
                          : "mango"
                  }
                >
                  + {tag}
                </SquishBadge>
              </motion.button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-3 pt-2">
          <JellyButton variant="blueberry" onClick={handleSave} disabled={saving}>
            <Save className="h-4 w-4" />
            {saving ? "Saving..." : "Save Interest Brain"}
          </JellyButton>
          {savedToast ? (
            <SquishBadge tone="mint">Saved!</SquishBadge>
          ) : null}
        </div>
      </BouncyCard>

      {/* VIP / Mute Rules Manager */}
      <BouncyCard className="space-y-4">
        <div>
          <h2 className="font-display text-xl font-bold text-plum">
            Stage 1 Sender Rules
          </h2>
          <p className="text-xs font-semibold text-plum/60">
            Cached in Redis — resolved in &lt;5ms with 0 LLM calls.
          </p>
        </div>

        <form onSubmit={handleCreateRule} className="space-y-3">
          <input
            type="text"
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            placeholder="sender@domain.com or domain.com"
            className="w-full rounded-2xl border-2 border-plum/12 bg-white px-4 py-2.5 text-sm font-semibold text-plum focus:border-blueberry focus:outline-none"
          />
          <div className="flex flex-wrap gap-2">
            <select
              value={patternType}
              onChange={(e) => setPatternType(e.target.value as RulePatternType)}
              className="rounded-2xl border-2 border-plum/12 bg-white px-3 py-2 text-xs font-extrabold text-plum"
            >
              <option value="email">Exact Email</option>
              <option value="domain">Domain</option>
            </select>
            <select
              value={action}
              onChange={(e) => setAction(e.target.value as RuleAction)}
              className="rounded-2xl border-2 border-plum/12 bg-white px-3 py-2 text-xs font-extrabold text-plum"
            >
              <option value="vip">Always VIP</option>
              <option value="mute">Mute / AI/Filtered</option>
            </select>
            <JellyButton type="submit" variant="mint" size="sm">
              <Plus className="h-4 w-4" />
              Add Rule
            </JellyButton>
          </div>
        </form>

        <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
          <AnimatePresence>
            {rules.map((r) => (
              <motion.div
                key={r.id}
                layout
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: 24, scale: 0.92 }}
                className="rounded-2xl border-2 border-plum/8 bg-white/90 px-3.5 py-2.5 flex items-center justify-between gap-2"
              >
                <div className="min-w-0 flex items-center gap-2">
                  <SquishBadge tone={r.action === "vip" ? "coral" : "mint"}>
                    {r.action.toUpperCase()}
                  </SquishBadge>
                  <span className="text-sm font-bold text-plum truncate">
                    {r.pattern}
                  </span>
                  <span className="text-[11px] font-semibold text-plum/50">
                    ({r.pattern_type})
                  </span>
                </div>
                <motion.button
                  type="button"
                  whileTap={{ scale: 0.85 }}
                  onClick={() => handleRemove(r)}
                  className="rounded-xl p-1.5 text-plum/50 hover:bg-[#FFE8EE] hover:text-[#A81D40] cursor-pointer"
                  aria-label={`Delete rule ${r.pattern}`}
                >
                  <Trash2 className="h-4 w-4" />
                </motion.button>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>

        <AnimatePresence>
          {deletedUndo ? (
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 12 }}
              className="rounded-2xl bg-plum text-white px-4 py-2.5 flex items-center justify-between gap-2"
            >
              <span className="text-xs font-bold">
                Deleted rule &ldquo;{deletedUndo.pattern}&rdquo;
              </span>
              <JellyButton variant="mango" size="sm" onClick={handleUndo}>
                <Undo2 className="h-3.5 w-3.5" />
                Undo
              </JellyButton>
            </motion.div>
          ) : null}
        </AnimatePresence>
      </BouncyCard>
    </div>
  );
}
