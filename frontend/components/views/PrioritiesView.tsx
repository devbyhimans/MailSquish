"use client";

import React, { useEffect, useState } from "react";
import {
  Briefcase,
  Building2,
  Check,
  CreditCard,
  Newspaper,
  Plane,
  Plus,
  Save,
  ShoppingBag,
  Trash2,
  Users,
  X,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Select,
  SenderAvatar,
  useToast,
  type BadgeVariant,
} from "@/components/ui";
import type {
  AuthUser,
  CategoryAction,
  CategoryKey,
  CategoryPrefs,
  RuleAction,
  RulePatternType,
  SenderRule,
  UserSettingsUpdate,
} from "@/lib/types";

const CATEGORIES: {
  key: CategoryKey;
  label: string;
  hint: string;
  icon: React.ReactNode;
  badgeClass: string;
}[] = [
  {
    key: "work",
    label: "Work",
    hint: "Colleagues, projects, and team threads",
    icon: <Building2 className="h-4 w-4" />,
    badgeClass:
      "bg-blue-50 text-blue-600 border-blue-100 dark:bg-blue-500/15 dark:text-blue-400 dark:border-blue-500/20",
  },
  {
    key: "jobs",
    label: "Jobs",
    hint: "Interviews, recruiters, and offers",
    icon: <Briefcase className="h-4 w-4" />,
    badgeClass:
      "bg-violet-50 text-violet-600 border-violet-100 dark:bg-violet-500/15 dark:text-violet-400 dark:border-violet-500/20",
  },
  {
    key: "banks",
    label: "Banks & Security",
    hint: "Alerts, statements, and sign-in codes",
    icon: <CreditCard className="h-4 w-4" />,
    badgeClass:
      "bg-emerald-50 text-emerald-600 border-emerald-100 dark:bg-emerald-500/15 dark:text-emerald-400 dark:border-emerald-500/20",
  },
  {
    key: "travel",
    label: "Travel",
    hint: "Flights, hotels, and bookings",
    icon: <Plane className="h-4 w-4" />,
    badgeClass:
      "bg-sky-50 text-sky-600 border-sky-100 dark:bg-sky-500/15 dark:text-sky-400 dark:border-sky-500/20",
  },
  {
    key: "shopping",
    label: "Shopping",
    hint: "Order updates and delivery notices",
    icon: <ShoppingBag className="h-4 w-4" />,
    badgeClass:
      "bg-amber-50 text-amber-600 border-amber-100 dark:bg-amber-500/15 dark:text-amber-400 dark:border-amber-500/20",
  },
  {
    key: "newsletters",
    label: "Newsletters",
    hint: "Digests, updates, and marketing blasts",
    icon: <Newspaper className="h-4 w-4" />,
    badgeClass:
      "bg-rose-50 text-rose-600 border-rose-100 dark:bg-rose-500/15 dark:text-rose-400 dark:border-rose-500/20",
  },
];

const CATEGORY_MODES: {
  id: CategoryAction;
  label: string;
  activeClass: string;
}[] = [
  {
    id: "instant",
    label: "Instant Alert",
    activeClass:
      "border border-[#F43F5E]/25 bg-[#F43F5E]/10 text-[#E11D48] shadow-sm dark:bg-[#F43F5E]/18 dark:text-[#FB7185]",
  },
  {
    id: "daily_summary",
    label: "Daily Summary",
    activeClass:
      "border border-[#635BFF]/25 bg-[#635BFF]/10 text-[#5147F5] shadow-sm dark:bg-[#7A73FF]/18 dark:text-[#A5B4FC]",
  },
  {
    id: "auto_skip",
    label: "Auto-Skip",
    activeClass:
      "border border-border-hairline bg-surface text-fg-secondary shadow-sm dark:bg-elevated dark:text-[#CBD5E1]",
  },
];

const RULE_ACTION_META: Record<
  RuleAction,
  { label: string; variant: BadgeVariant }
> = {
  super_important: { label: "Super Important", variant: "urgent" },
  keep_inbox: { label: "Keep in Inbox", variant: "healthy" },
  daily_summary: { label: "Daily Summary", variant: "interesting" },
  always_skip: { label: "Always Skip", variant: "neutral" },
};

const SUGGESTED_KEYWORDS = [
  "interview",
  "offer letter",
  "invoice",
  "flight",
  "deadline",
];

function parseDomainList(raw: string | null | undefined): string[] {
  if (!raw) return [];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of raw.replace(/;/g, ",").split(",")) {
    let d = part.trim().toLowerCase().replace(/^@/, "");
    if (d.includes("@")) {
      d = d.split("@")[1]?.trim() ?? "";
    }
    if (d && !seen.has(d)) {
      seen.add(d);
      out.push(d);
    }
  }
  return out;
}

interface PrioritiesViewProps {
  user: AuthUser;
  rules: SenderRule[];
  onSaveSettings: (payload: UserSettingsUpdate) => Promise<void>;
  onAddRule: (payload: {
    pattern: string;
    pattern_type: RulePatternType;
    action: RuleAction;
    label?: string | null;
  }) => Promise<void>;
  onDeleteRule: (rule: SenderRule) => Promise<void>;
}

export function PrioritiesView({
  user,
  rules,
  onSaveSettings,
  onAddRule,
  onDeleteRule,
}: PrioritiesViewProps) {
  const { push } = useToast();

  const [categoryPrefs, setCategoryPrefs] = useState<CategoryPrefs>(
    user.category_prefs
  );
  const [workDomains, setWorkDomains] = useState<string[]>(() =>
    parseDomainList(user.work_domain)
  );
  const [newDomain, setNewDomain] = useState("");
  const [keywords, setKeywords] = useState<string[]>(
    user.keyword_boosters ?? []
  );
  const [newKeyword, setNewKeyword] = useState("");
  const [extraNotes, setExtraNotes] = useState(user.interests_prompt ?? "");
  const [saving, setSaving] = useState(false);
  const [savedState, setSavedState] = useState(false);

  // People & Companies rule creator
  const [pattern, setPattern] = useState("");
  const [patternType, setPatternType] = useState<RulePatternType>("email");
  const [ruleLabel, setRuleLabel] = useState("");
  const [action, setAction] = useState<RuleAction>("super_important");
  const [addingRule, setAddingRule] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    setCategoryPrefs(user.category_prefs);
    setWorkDomains(parseDomainList(user.work_domain));
    setKeywords(user.keyword_boosters ?? []);
    setExtraNotes(user.interests_prompt ?? "");
  }, [user]);

  const handleCategoryChange = (key: CategoryKey, mode: CategoryAction) => {
    setCategoryPrefs((prev) => ({ ...prev, [key]: mode }));
  };

  const handleAddDomain = (raw?: string) => {
    const incoming = parseDomainList(raw ?? newDomain);
    if (incoming.length === 0) {
      setNewDomain("");
      return;
    }
    setWorkDomains((prev) => {
      const next = [...prev];
      for (const d of incoming) {
        if (!next.includes(d)) next.push(d);
      }
      return next;
    });
    setNewDomain("");
  };

  const handleRemoveDomain = (domain: string) => {
    setWorkDomains((prev) => prev.filter((item) => item !== domain));
  };

  const handleAddKeyword = (raw?: string) => {
    const candidate = (raw ?? newKeyword).trim();
    if (!candidate) return;
    if (keywords.some((k) => k.toLowerCase() === candidate.toLowerCase())) {
      setNewKeyword("");
      return;
    }
    setKeywords((prev) => [...prev, candidate]);
    setNewKeyword("");
  };

  const handleRemoveKeyword = (kw: string) => {
    setKeywords((prev) => prev.filter((item) => item !== kw));
  };

  const handleSavePreferences = async () => {
    setSaving(true);
    try {
      // Include any domain/keyword still typed in the input box without requiring Enter first
      const pendingDomains = parseDomainList(newDomain);
      const mergedDomains = [...workDomains];
      for (const d of pendingDomains) {
        if (!mergedDomains.includes(d)) mergedDomains.push(d);
      }
      const pendingKw = newKeyword.trim();
      const mergedKeywords =
        pendingKw &&
        !keywords.some((k) => k.toLowerCase() === pendingKw.toLowerCase())
          ? [...keywords, pendingKw]
          : keywords;

      await onSaveSettings({
        category_prefs: categoryPrefs,
        work_domain:
          mergedDomains.length > 0 ? mergedDomains.join(", ") : null,
        keyword_boosters: mergedKeywords,
        interests_prompt: extraNotes.trim(),
      });
      setWorkDomains(mergedDomains);
      setNewDomain("");
      setKeywords(mergedKeywords);
      setNewKeyword("");
      setSavedState(true);
      push({
        tone: "success",
        title: "Priorities saved",
        description: "New emails will follow your updated preferences.",
      });
      setTimeout(() => setSavedState(false), 2000);
    } catch (err) {
      push({
        tone: "error",
        title: "Could not save priorities",
        description: err instanceof Error ? err.message : "Please try again.",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = pattern.trim().toLowerCase().replace(/^@/, "");
    if (!cleaned) return;
    setAddingRule(true);
    try {
      await onAddRule({
        pattern: cleaned,
        pattern_type: patternType,
        action,
        label: ruleLabel.trim() || null,
      });
      setPattern("");
      setRuleLabel("");
      push({
        tone: "success",
        title: "Person or company saved",
        description: `${cleaned} → ${RULE_ACTION_META[action].label}`,
      });
    } catch (err) {
      push({
        tone: "error",
        title: "Could not add rule",
        description: err instanceof Error ? err.message : "Please try again.",
      });
    } finally {
      setAddingRule(false);
    }
  };

  const handleRemoveRule = async (rule: SenderRule) => {
    setDeletingId(rule.id);
    try {
      await onDeleteRule(rule);
      push({
        tone: "info",
        title: "Removed from Priorities",
        description: rule.pattern,
        actionLabel: "Undo",
        onAction: async () => {
          await onAddRule({
            pattern: rule.pattern,
            pattern_type: rule.pattern_type,
            action: rule.action,
            label: rule.label,
          });
          push({
            tone: "success",
            title: "Restored",
            description: rule.pattern,
          });
        },
      });
    } catch (err) {
      push({
        tone: "error",
        title: "Could not remove",
        description: err instanceof Error ? err.message : "Please try again.",
      });
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Categories */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Categories</CardTitle>
            <CardDescription>
              Choose how each kind of email should reach you.
            </CardDescription>
          </div>
          <Button
            variant="primary"
            size="sm"
            loading={saving}
            onClick={() => void handleSavePreferences()}
          >
            {savedState ? (
              <Check className="h-3.5 w-3.5 text-[#10B981]" />
            ) : (
              <Save className="h-3.5 w-3.5" />
            )}
            {savedState ? "Saved" : "Save changes"}
          </Button>
        </CardHeader>

        <div className="divide-y divide-border-hairline">
          {CATEGORIES.map((cat) => {
            const current = categoryPrefs[cat.key] ?? "instant";
            return (
              <div
                key={cat.key}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-5 py-3.5"
              >
                <div className="flex items-start gap-3">
                  <span
                    className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border ${cat.badgeClass}`}
                  >
                    {cat.icon}
                  </span>
                  <div>
                    <div className="text-sm font-medium text-fg">
                      {cat.label}
                    </div>
                    <div className="text-xs text-fg-muted">{cat.hint}</div>
                  </div>
                </div>

                <div className="inline-flex gap-0.5 rounded-lg border border-border-hairline bg-canvas p-0.5 self-start sm:self-auto">
                  {CATEGORY_MODES.map((m) => {
                    const active = current === m.id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => handleCategoryChange(cat.key, m.id)}
                        className={`rounded-md px-2.5 py-1 text-xs font-medium transition-all whitespace-nowrap cursor-pointer ${
                          active
                            ? m.activeClass
                            : "border border-transparent text-fg-secondary hover:text-fg"
                        }`}
                      >
                        {m.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Work Domain & Keywords */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Work or college domains</CardTitle>
              <CardDescription>
                Add one or more domains. Direct messages from colleagues stay
                Important; automated notices and emails where you are only
                CC&apos;d go quietly into Updates.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex gap-2">
              <input
                type="text"
                value={newDomain}
                onChange={(e) => setNewDomain(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === ",") {
                    e.preventDefault();
                    handleAddDomain();
                  }
                }}
                placeholder="nitw.ac.in, company.com"
                className="precision-input h-9 flex-1 rounded-lg px-3 text-xs"
              />
              <Button
                variant="secondary"
                size="md"
                onClick={() => handleAddDomain()}
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </Button>
            </div>

            {workDomains.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {workDomains.map((domain) => (
                  <span
                    key={domain}
                    className="inline-flex items-center gap-1 rounded-md border border-[#635BFF]/20 bg-[#635BFF]/10 px-2.5 py-1 text-xs font-medium text-[#4F46E5] dark:bg-[#7A73FF]/18 dark:text-[#A5B4FC]"
                  >
                    @{domain}
                    <button
                      type="button"
                      aria-label={`Remove domain ${domain}`}
                      onClick={() => handleRemoveDomain(domain)}
                      className="cursor-pointer opacity-70 hover:opacity-100"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-[11px] text-fg-muted">
                Leave empty if you don&apos;t need special work/college
                handling. You can also paste multiple domains separated by
                commas.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Priority keywords</CardTitle>
              <CardDescription>
                Any email mentioning these words is bumped to Important so you
                won&apos;t miss it.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex gap-2">
              <input
                type="text"
                value={newKeyword}
                onChange={(e) => setNewKeyword(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    handleAddKeyword();
                  }
                }}
                placeholder="Add a phrase, e.g. offer letter"
                className="precision-input h-9 flex-1 rounded-lg px-3 text-xs"
              />
              <Button
                variant="secondary"
                size="md"
                onClick={() => handleAddKeyword()}
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </Button>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {keywords.map((kw) => (
                <span
                  key={kw}
                  className="inline-flex items-center gap-1 rounded-md border border-[#635BFF]/20 bg-[#635BFF]/10 px-2.5 py-1 text-xs font-medium text-[#4F46E5] dark:bg-[#7A73FF]/18 dark:text-[#A5B4FC]"
                >
                  {kw}
                  <button
                    type="button"
                    aria-label={`Remove keyword ${kw}`}
                    onClick={() => handleRemoveKeyword(kw)}
                    className="cursor-pointer opacity-70 hover:opacity-100"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
              {SUGGESTED_KEYWORDS.filter(
                (s) => !keywords.some((k) => k.toLowerCase() === s.toLowerCase())
              ).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => handleAddKeyword(s)}
                  className="inline-flex items-center gap-1 rounded-md border border-border-hairline bg-canvas px-2 py-1 text-xs text-fg-muted hover:border-border-hover hover:text-fg cursor-pointer"
                >
                  <Plus className="h-3 w-3" />
                  {s}
                </button>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Optional Extra Notes */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Extra notes (optional)</CardTitle>
            <CardDescription>
              Anything else we should keep an eye out for, written in your own
              words.
            </CardDescription>
          </div>
          <span className="text-[11px] text-fg-muted tabular-nums">
            {extraNotes.length} / 1500
          </span>
        </CardHeader>
        <CardContent className="space-y-3">
          <textarea
            rows={2}
            maxLength={1500}
            value={extraNotes}
            onChange={(e) => setExtraNotes(e.target.value)}
            placeholder="For example: Always highlight messages from my landlord or exam office."
            className="precision-input w-full rounded-lg px-3.5 py-2.5 text-sm leading-relaxed"
          />
          <div className="flex justify-end">
            <Button
              variant="secondary"
              size="sm"
              loading={saving}
              onClick={() => void handleSavePreferences()}
            >
              <Save className="h-3.5 w-3.5" />
              Save all preferences
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* People & Companies 4-tier rules */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>People &amp; companies</CardTitle>
            <CardDescription>
              Set an exact rule for a specific address or an entire domain.
            </CardDescription>
          </div>
          <Badge variant="neutral">{rules.length} saved</Badge>
        </CardHeader>

        <form
          onSubmit={(e) => void handleCreateRule(e)}
          className="grid grid-cols-1 md:grid-cols-12 gap-2.5 border-b border-border-hairline bg-canvas/40 px-5 py-3.5"
        >
          <div className="md:col-span-2 inline-flex rounded-lg border border-border-hairline bg-surface p-0.5">
            {(["email", "domain"] as RulePatternType[]).map((t) => {
              const active = patternType === t;
              return (
                <button
                  key={t}
                  type="button"
                  onClick={() => setPatternType(t)}
                  className={`flex-1 rounded-md px-2 py-1 text-xs font-medium capitalize transition-colors cursor-pointer ${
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
              patternType === "email" ? "manager@company.com" : "company.com"
            }
            className="precision-input md:col-span-4 h-9 rounded-lg px-3 text-xs"
          />

          <input
            type="text"
            value={ruleLabel}
            onChange={(e) => setRuleLabel(e.target.value)}
            placeholder="Note (e.g. My Manager)"
            className="precision-input md:col-span-2 h-9 rounded-lg px-3 text-xs"
          />

          <Select
            value={action}
            onChange={(val) => setAction(val)}
            ariaLabel="Priority level"
            className="md:col-span-2"
            options={[
              { value: "super_important", label: "Super Important" },
              { value: "keep_inbox", label: "Keep in Inbox" },
              { value: "daily_summary", label: "Daily Summary" },
              { value: "always_skip", label: "Always Skip" },
            ]}
          />

          <Button
            type="submit"
            variant="primary"
            size="md"
            loading={addingRule}
            className="md:col-span-2"
          >
            <Plus className="h-3.5 w-3.5" />
            Add
          </Button>
        </form>

        {rules.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={<Users className="h-5 w-5" />}
              title="No special rules yet"
              description="Add a person or company above to always highlight, keep, summarize, or skip their emails."
            />
          </div>
        ) : (
          <div className="divide-y divide-border-hairline">
            {rules.map((rule) => {
              const meta =
                RULE_ACTION_META[rule.action] ?? RULE_ACTION_META.keep_inbox;
              return (
                <div
                  key={rule.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 hover:bg-elevated/40"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <SenderAvatar
                      sender={rule.label || rule.pattern}
                      size="sm"
                    />
                    <div className="flex min-w-0 flex-wrap items-center gap-2">
                      <span className="truncate text-xs font-medium text-fg">
                        {rule.pattern_type === "domain"
                          ? `@${rule.pattern}`
                          : rule.pattern}
                      </span>
                      {rule.label ? (
                        <span className="text-xs text-fg-muted">
                          {rule.label}
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5">
                    <Badge variant={meta.variant} dot>
                      {meta.label}
                    </Badge>
                    <Button
                      variant="ghost"
                      size="icon"
                      loading={deletingId === rule.id}
                      aria-label={`Remove rule for ${rule.pattern}`}
                      onClick={() => void handleRemoveRule(rule)}
                      className="text-fg-muted hover:text-[#F43F5E]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
