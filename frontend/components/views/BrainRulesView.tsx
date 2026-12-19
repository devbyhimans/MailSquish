"use client";

import React, { useEffect, useState } from "react";
import { Check, Plus, Save, SlidersHorizontal, Trash2 } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  useToast,
} from "@/components/ui";
import type { RuleAction, RulePatternType, SenderRule } from "@/lib/types";

const PRESET_TOPICS = [
  "Job Interviews",
  "Bank & OTPs",
  "Flight & Travel",
  "Engineering Newsletters",
  "Recruiters",
  "Invoices & Receipts",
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
  const { push } = useToast();
  const [prompt, setPrompt] = useState(interests);
  const [saving, setSaving] = useState(false);
  const [savedState, setSavedState] = useState(false);

  const [pattern, setPattern] = useState("");
  const [patternType, setPatternType] = useState<RulePatternType>("email");
  const [action, setAction] = useState<RuleAction>("vip");
  const [adding, setAdding] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    setPrompt(interests);
  }, [interests]);

  const handleSave = async () => {
    if (!prompt.trim()) return;
    setSaving(true);
    try {
      await onSaveInterests(prompt.trim());
      setSavedState(true);
      push({
        tone: "success",
        title: "Interest profile updated",
        description: "New triage criteria will apply to incoming Stage 2 emails.",
      });
      setTimeout(() => setSavedState(false), 2000);
    } catch (err) {
      push({
        tone: "error",
        title: "Failed to save profile",
        description: err instanceof Error ? err.message : "Request failed",
      });
    } finally {
      setSaving(false);
    }
  };

  const toggleTopic = (topic: string) => {
    const lower = prompt.toLowerCase();
    const target = topic.toLowerCase();
    if (lower.includes(target)) {
      const cleaned = prompt
        .split(",")
        .map((s) => s.trim())
        .filter((s) => s.length > 0 && s.toLowerCase() !== target)
        .join(", ");
      setPrompt(cleaned);
    } else {
      setPrompt((prev) => (prev.trim() ? `${prev.trim().replace(/\.$/, "")}, ${topic}` : topic));
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = pattern.trim().toLowerCase();
    if (!trimmed) return;
    setAdding(true);
    try {
      await onAddRule({
        pattern: trimmed,
        pattern_type: patternType,
        action,
      });
      setPattern("");
      push({
        tone: "success",
        title: `Rule added (${action.toUpperCase()})`,
        description: trimmed,
      });
    } catch (err) {
      push({
        tone: "error",
        title: "Failed to add rule",
        description: err instanceof Error ? err.message : "Request failed",
      });
    } finally {
      setAdding(false);
    }
  };

  const handleRemove = async (rule: SenderRule) => {
    setDeletingId(rule.id);
    try {
      await onDeleteRule(rule);
      push({
        tone: "info",
        title: "Rule deleted",
        description: rule.pattern,
        actionLabel: "Undo",
        onAction: async () => {
          await onAddRule({
            pattern: rule.pattern,
            pattern_type: rule.pattern_type,
            action: rule.action,
          });
          push({
            tone: "success",
            title: "Rule restored",
            description: rule.pattern,
          });
        },
      });
    } catch (err) {
      push({
        tone: "error",
        title: "Failed to delete rule",
        description: err instanceof Error ? err.message : "Request failed",
      });
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Section: Interest Brain Card */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Interest Brain</CardTitle>
            <CardDescription>
              Plain-English triage instructions passed safely into Stage 2 LLM classification.
            </CardDescription>
          </div>
          <span className="font-mono text-[11px] text-fg-muted tabular-nums">
            {prompt.length} / 1500
          </span>
        </CardHeader>

        <CardContent className="space-y-4">
          <textarea
            rows={4}
            maxLength={1500}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe which emails are urgent, interesting, or safe to archive..."
            className="precision-input w-full rounded-lg px-3.5 py-3 text-sm leading-relaxed"
          />

          <div className="space-y-2">
            <div className="text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              Preset Topics
            </div>
            <div className="flex flex-wrap gap-2">
              {PRESET_TOPICS.map((topic) => {
                const active = prompt.toLowerCase().includes(topic.toLowerCase());
                return (
                  <button
                    key={topic}
                    type="button"
                    onClick={() => toggleTopic(topic)}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                      active
                        ? "border-[#6366F1]/40 bg-[#6366F1]/12 text-[#4F46E5] dark:text-[#A5B4FC]"
                        : "border-border-hairline bg-canvas text-fg-secondary hover:border-border-hover hover:text-fg"
                    }`}
                  >
                    {active ? <Check className="h-3 w-3" /> : <Plus className="h-3 w-3" />}
                    {topic}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-border-hairline pt-4">
            <Button
              variant="primary"
              size="sm"
              loading={saving}
              onClick={() => void handleSave()}
            >
              {savedState ? (
                <Check className="h-3.5 w-3.5 text-[#10B981]" />
              ) : (
                <Save className="h-3.5 w-3.5" />
              )}
              {savedState ? "Saved" : "Save Profile"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Bottom Section: Stage 1 Sender Rules */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Stage 1 Sender Rules</CardTitle>
            <CardDescription>
              Deterministic rules cached in Redis — resolved in &lt;5ms with zero LLM calls.
            </CardDescription>
          </div>
          <Badge variant="neutral" mono>
            {rules.length} active
          </Badge>
        </CardHeader>

        {/* Inline Add Rule Bar */}
        <form
          onSubmit={(e) => void handleCreateRule(e)}
          className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 border-b border-border-hairline bg-canvas/40 px-5 py-3.5"
        >
          <div className="inline-flex shrink-0 rounded-lg border border-border-hairline bg-surface p-0.5">
            {(["email", "domain"] as RulePatternType[]).map((t) => {
              const active = patternType === t;
              return (
                <button
                  key={t}
                  type="button"
                  onClick={() => setPatternType(t)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium capitalize transition-colors cursor-pointer ${
                    active
                      ? "bg-elevated text-fg"
                      : "text-fg-secondary hover:text-fg"
                  }`}
                >
                  {t}
                </button>
              );
            })}
          </div>

          <input
            type="text"
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            placeholder={
              patternType === "email"
                ? "alerts@company.com"
                : "newsletter.example.com"
            }
            className="precision-input h-9 flex-1 rounded-lg px-3 font-mono text-xs"
          />

          <select
            value={action}
            onChange={(e) => setAction(e.target.value as RuleAction)}
            aria-label="Rule action"
            className="precision-input h-9 rounded-lg px-3 text-xs font-medium cursor-pointer"
          >
            <option value="vip">VIP (Always Inbox)</option>
            <option value="mute">Mute (AI/Filtered)</option>
          </select>

          <Button type="submit" variant="primary" size="md" loading={adding}>
            <Plus className="h-3.5 w-3.5" />
            Add Rule
          </Button>
        </form>

        {/* Rules Table */}
        {rules.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={<SlidersHorizontal className="h-5 w-5" />}
              title="No sender rules configured"
              description="Add an exact email or domain rule above to bypass LLM classification deterministically."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left border-collapse">
              <thead>
                <tr className="border-b border-border-hairline bg-canvas/50 text-[11px] font-medium uppercase tracking-wider text-fg-muted">
                  <th className="px-5 py-2.5">Match Value</th>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">Action</th>
                  <th className="px-4 py-2.5">Source</th>
                  <th className="px-5 py-2.5 text-right">Remove</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-hairline text-xs">
                {rules.map((rule) => (
                  <tr
                    key={rule.id}
                    className="transition-colors hover:bg-elevated/50"
                  >
                    <td className="px-5 py-3 font-mono text-fg">
                      {rule.pattern}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant="neutral" mono>
                        {rule.pattern_type}
                      </Badge>
                    </td>
                    <td className="px-4 py-3">
                      <Badge
                        variant={rule.action === "vip" ? "healthy" : "neutral"}
                        dot
                      >
                        {rule.action === "vip" ? "VIP" : "Mute"}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-fg-muted">Manual / Rule</td>
                    <td className="px-5 py-3 text-right">
                      <Button
                        variant="ghost"
                        size="icon"
                        loading={deletingId === rule.id}
                        aria-label={`Delete rule ${rule.pattern}`}
                        onClick={() => void handleRemove(rule)}
                        className="text-fg-muted hover:text-[#F43F5E]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
