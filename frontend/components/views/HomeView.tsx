"use client";

import React, { useMemo, useState } from "react";
import {
  Archive,
  Bell,
  ChevronRight,
  Eye,
  Mail,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  SenderAvatar,
  Skeleton,
  type BadgeVariant,
} from "@/components/ui";
import type {
  AuthUser,
  Bucket,
  PreviewRecentResponse,
  ProcessedEmail,
} from "@/lib/types";

const BUCKET_META: Record<Bucket, { label: string; variant: BadgeVariant }> = {
  urgent: { label: "Important", variant: "urgent" },
  interesting: { label: "Updates", variant: "interesting" },
  useless: { label: "Skipped", variant: "neutral" },
  uncertain: { label: "Needs Review", variant: "uncertain" },
};

function formatSenderName(sender: string): string {
  const idx = sender.indexOf("<");
  if (idx > 0) return sender.slice(0, idx).trim().replace(/^"|"$/g, "");
  return sender;
}

interface HomeViewProps {
  user: AuthUser;
  emails: ProcessedEmail[];
  loading?: boolean;
  onInspectEmail: (email: ProcessedEmail) => void;
  onOpenSettings: () => void;
  onPreviewRecent: () => Promise<PreviewRecentResponse>;
}

export function HomeView({
  user,
  emails,
  loading = false,
  onInspectEmail,
  onOpenSettings,
  onPreviewRecent,
}: HomeViewProps) {
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewData, setPreviewData] = useState<PreviewRecentResponse | null>(
    null
  );

  const counts = useMemo(() => {
    let important = 0;
    let updates = 0;
    let cleaned = 0;
    for (const e of emails) {
      if (e.bucket === "urgent") important += 1;
      else if (e.bucket === "interesting" || e.bucket === "uncertain")
        updates += 1;
      else cleaned += 1;
    }
    return { important, updates, cleaned };
  }, [emails]);

  const handleRunPreview = async () => {
    setPreviewLoading(true);
    try {
      const res = await onPreviewRecent();
      setPreviewData(res);
    } finally {
      setPreviewLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Safe Mode gentle callout */}
      {user.safe_mode ? (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-emerald-200/80 bg-emerald-50/85 px-4 py-3 dark:border-emerald-500/25 dark:bg-emerald-950/35">
          <div className="flex items-start gap-2.5 text-xs">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#10B981]" />
            <div>
              <p className="font-medium text-fg">
                Safe Mode is on — nothing is moved out of your Inbox yet
              </p>
              <p className="mt-0.5 text-fg-secondary">
                Low-priority mail gets the{" "}
                <span className="font-medium text-fg">MailSquish/Cleaned</span>{" "}
                label so you can review how sorting looks first.
              </p>
            </div>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={onOpenSettings}
            className="shrink-0 bg-white dark:bg-elevated"
          >
            Manage in Settings
          </Button>
        </div>
      ) : null}

      {/* Calm 3-card summary strip with colored top accent bars */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="relative overflow-hidden">
          <div className="h-[3px] w-full bg-[#F43F5E]" aria-hidden="true" />
          <div className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-fg-secondary">
                Important
              </span>
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-rose-50 text-[#F43F5E] dark:bg-rose-500/15 dark:text-[#FB7185]">
                <Bell className="h-4 w-4" />
              </span>
            </div>
            {loading ? (
              <Skeleton className="mt-2 h-8 w-14" />
            ) : (
              <div className="mt-1.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
                {counts.important}
              </div>
            )}
            <p className="mt-1.5 text-xs text-fg-muted">
              Kept in Inbox with quick alerts
            </p>
          </div>
        </Card>

        <Card className="relative overflow-hidden">
          <div className="h-[3px] w-full bg-[#635BFF]" aria-hidden="true" />
          <div className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-fg-secondary">
                Updates
              </span>
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-[#635BFF]/10 text-[#635BFF] dark:bg-[#7A73FF]/18 dark:text-[#A5B4FC]">
                <Mail className="h-4 w-4" />
              </span>
            </div>
            {loading ? (
              <Skeleton className="mt-2 h-8 w-14" />
            ) : (
              <div className="mt-1.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
                {counts.updates}
              </div>
            )}
            <p className="mt-1.5 text-xs text-fg-muted">
              Easy to scan in your Daily Brief
            </p>
          </div>
        </Card>

        <Card className="relative overflow-hidden">
          <div className="h-[3px] w-full bg-[#10B981]" aria-hidden="true" />
          <div className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-fg-secondary">
                Cleaned safely
              </span>
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-[#10B981] dark:bg-emerald-500/15 dark:text-[#34D399]">
                <Archive className="h-4 w-4" />
              </span>
            </div>
            {loading ? (
              <Skeleton className="mt-2 h-8 w-14" />
            ) : (
              <div className="mt-1.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
                {counts.cleaned}
              </div>
            )}
            <p className="mt-1.5 text-xs text-fg-muted">
              Labeled, never deleted
            </p>
          </div>
        </Card>
      </div>

      {/* Preview last 5 emails read-only panel */}
      {previewData ? (
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Eye className="h-4 w-4 text-[#635BFF] dark:text-[#8E88FF]" />
                Read-only preview ({previewData.items.length} emails)
              </CardTitle>
              <CardDescription>
                {previewData.source === "gmail"
                  ? "Checked your latest Gmail Inbox messages without changing a single label."
                  : "Sample inbox preview — connect Gmail to preview your own messages."}
              </CardDescription>
            </div>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Close preview"
              onClick={() => setPreviewData(null)}
            >
              <X className="h-4 w-4" />
            </Button>
          </CardHeader>

          <div className="divide-y divide-border-hairline">
            {previewData.items.map((item) => {
              const meta = BUCKET_META[item.bucket];
              return (
                <div
                  key={item.gmail_message_id}
                  className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 px-5 py-3.5"
                >
                  <div className="flex min-w-0 flex-1 items-start gap-3">
                    <SenderAvatar sender={item.sender} size="sm" className="mt-0.5" />
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-xs font-medium text-fg">
                          {formatSenderName(item.sender)}
                        </span>
                        <Badge variant={meta.variant} dot>
                          {meta.label}
                        </Badge>
                        {item.action_needed ? (
                          <Badge variant="uncertain">{item.action_needed}</Badge>
                        ) : null}
                      </div>
                      <p className="text-xs font-medium text-fg">
                        {item.subject}
                      </p>
                      <p className="text-xs text-fg-secondary">
                        {item.summary_bullets?.[0] || item.summary}
                      </p>
                    </div>
                  </div>
                  <span className="shrink-0 text-[11px] text-fg-muted">
                    {item.would_clean
                      ? item.safe_mode
                        ? "Would label only"
                        : "Would move to Cleaned"
                      : "Stays in Inbox"}
                  </span>
                </div>
              );
            })}
          </div>
        </Card>
      ) : null}

      {/* Recent Mail Feed */}
      <Card className="overflow-hidden">
        <CardHeader className="flex-wrap">
          <div>
            <CardTitle>Recent mail</CardTitle>
            <CardDescription>
              Tap any message to read the summary, adjust priority, or move it.
            </CardDescription>
          </div>
          <Button
            variant="primary"
            size="sm"
            loading={previewLoading}
            onClick={() => void handleRunPreview()}
          >
            <Eye className="h-3.5 w-3.5" />
            Preview my last 5 emails
          </Button>
        </CardHeader>

        {loading ? (
          <div className="divide-y divide-border-hairline">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center gap-4 px-5 py-3.5">
                <Skeleton className="h-8 w-8 rounded-full" />
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-4 flex-1" />
                <Skeleton className="h-5 w-20" />
              </div>
            ))}
          </div>
        ) : emails.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={<Sparkles className="h-5 w-5" />}
              title="All quiet for now"
              description="As new messages arrive, MailSquish will summarize them here and keep important ones easy to spot."
              actionLabel="Preview my last 5 emails"
              onAction={() => void handleRunPreview()}
            />
          </div>
        ) : (
          <div className="divide-y divide-border-hairline">
            {emails.map((email) => {
              const meta = BUCKET_META[email.bucket];
              const previewLine =
                email.summary_bullets && email.summary_bullets.length > 0
                  ? email.summary_bullets[0]
                  : email.summary;
              const stripeClass =
                email.bucket === "urgent"
                  ? "bg-[#F43F5E]"
                  : email.bucket === "interesting"
                    ? "bg-[#635BFF]"
                    : "bg-transparent";
              return (
                <button
                  key={email.id}
                  type="button"
                  onClick={() => onInspectEmail(email)}
                  className="group relative flex w-full items-center gap-3.5 px-5 py-3.5 text-left transition-colors hover:bg-elevated/60 cursor-pointer"
                >
                  <span
                    className={`absolute bottom-0 left-0 top-0 w-[2.5px] ${stripeClass}`}
                    aria-hidden="true"
                  />
                  <SenderAvatar sender={email.sender} />
                  <div className="w-28 shrink-0 sm:w-36">
                    <div className="truncate text-xs font-medium text-fg">
                      {formatSenderName(email.sender)}
                    </div>
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-xs font-medium text-fg">
                        {email.subject}
                      </span>
                      {email.action_needed ? (
                        <span className="hidden shrink-0 rounded-md border border-[#F59E0B]/30 bg-[#F59E0B]/10 px-1.5 py-0.5 text-[10px] font-medium text-[#B45309] dark:text-[#FBBF24] sm:inline">
                          {email.action_needed}
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-0.5 truncate text-xs text-fg-muted">
                      {previewLine}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2.5">
                    <Badge variant={meta.variant} dot>
                      {meta.label}
                    </Badge>
                    <ChevronRight className="h-3.5 w-3.5 text-fg-muted transition-transform group-hover:translate-x-0.5" />
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
