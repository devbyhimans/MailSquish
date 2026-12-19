"use client";

import React, { useState } from "react";
import {
  Activity,
  ChevronRight,
  Inbox,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Terminal,
  Zap,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  EmptyState,
  Skeleton,
  type BadgeVariant,
} from "@/components/ui";
import type {
  Bucket,
  CircuitState,
  OverviewStats,
  ProcessedEmail,
} from "@/lib/types";

const BUCKET_META: Record<Bucket, { label: string; variant: BadgeVariant }> = {
  urgent: { label: "Urgent", variant: "urgent" },
  interesting: { label: "Interesting", variant: "interesting" },
  useless: { label: "Filtered", variant: "neutral" },
  uncertain: { label: "Uncertain", variant: "uncertain" },
};

const CIRCUIT_VARIANT: Record<CircuitState, BadgeVariant> = {
  CLOSED: "healthy",
  OPEN: "urgent",
  HALF_OPEN: "uncertain",
};

function formatSenderName(sender: string): string {
  const idx = sender.indexOf("<");
  if (idx > 0) return sender.slice(0, idx).trim();
  return sender;
}

interface OverviewViewProps {
  stats: OverviewStats;
  loading?: boolean;
  onRefresh: () => Promise<void> | void;
  onResetRouter: () => Promise<void>;
  onOpenSimulator: () => void;
  onInspectEmail: (email: ProcessedEmail) => void;
}

export function OverviewView({
  stats,
  loading = false,
  onRefresh,
  onResetRouter,
  onOpenSimulator,
  onInspectEmail,
}: OverviewViewProps) {
  const [resetting, setResetting] = useState(false);

  const handleReset = async () => {
    setResetting(true);
    try {
      await onResetRouter();
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card padded>
          <div className="flex items-center justify-between text-xs font-medium text-fg-secondary">
            <span>Emails Processed</span>
            <Inbox className="h-3.5 w-3.5 text-fg-muted" />
          </div>
          {loading ? (
            <Skeleton className="mt-3 h-8 w-20" />
          ) : (
            <div className="mt-2.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
              {stats.total_processed}
            </div>
          )}
          <div className="mt-2 flex items-center gap-2 text-xs text-fg-muted tabular-nums">
            <span>{stats.pending_jobs} pending</span>
            <span>·</span>
            <span
              className={stats.dlq_jobs > 0 ? "text-[#F43F5E] font-medium" : ""}
            >
              {stats.dlq_jobs} DLQ
            </span>
          </div>
        </Card>

        <Card padded>
          <div className="flex items-center justify-between text-xs font-medium text-fg-secondary">
            <span>Stage 1 Hit Rate</span>
            <Zap className="h-3.5 w-3.5 text-[#10B981]" />
          </div>
          {loading ? (
            <Skeleton className="mt-3 h-8 w-24" />
          ) : (
            <div className="mt-2.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
              {stats.stage1_hit_rate}%
            </div>
          )}
          <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-elevated">
            <div
              className="h-full rounded-full bg-[#10B981] transition-all duration-300"
              style={{ width: `${Math.min(100, Math.max(0, stats.stage1_hit_rate))}%` }}
            />
          </div>
        </Card>

        <Card padded>
          <div className="flex items-center justify-between text-xs font-medium text-fg-secondary">
            <span>Noise Filtered</span>
            <ShieldCheck className="h-3.5 w-3.5 text-fg-muted" />
          </div>
          {loading ? (
            <Skeleton className="mt-3 h-8 w-16" />
          ) : (
            <div className="mt-2.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
              {stats.filtered_count}
            </div>
          )}
          <p className="mt-2 text-xs text-fg-muted">
            Labeled <span className="font-mono">AI/Filtered</span> · never deleted
          </p>
        </Card>

        <Card padded>
          <div className="flex items-center justify-between text-xs font-medium text-fg-secondary">
            <span>Important Rescued</span>
            <Activity className="h-3.5 w-3.5 text-[#818CF8]" />
          </div>
          {loading ? (
            <Skeleton className="mt-3 h-8 w-16" />
          ) : (
            <div className="mt-2.5 text-3xl font-semibold tracking-tight text-fg tabular-nums">
              {stats.rescued_count}
            </div>
          )}
          <p className="mt-2 text-xs text-fg-muted tabular-nums">
            {stats.stage2_count} LLM · {stats.uncertain_count} uncertain
          </p>
        </Card>
      </div>

      {/* LLM Router & Circuit Breaker Telemetry Strip */}
      <Card>
        <CardHeader className="flex-wrap">
          <div>
            <CardTitle>LLM Router &amp; Circuit Breakers</CardTitle>
            <CardDescription>
              Failover sequence: Groq → Gemini → Cloudflare Workers AI
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={() => void onRefresh()}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
            <Button
              variant="secondary"
              size="sm"
              loading={resetting}
              onClick={() => void handleReset()}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Circuits
            </Button>
          </div>
        </CardHeader>

        <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-border-hairline">
          {stats.providers.map((p) => (
            <div
              key={p.provider}
              className="flex flex-col justify-between gap-3 px-5 py-4"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-medium capitalize text-fg">
                  {p.provider === "cloudflare" ? "Cloudflare AI" : p.provider}
                </span>
                <Badge
                  variant={CIRCUIT_VARIANT[p.state]}
                  dot
                  pulse={p.state === "CLOSED"}
                  mono
                >
                  {p.state}
                </Badge>
              </div>
              <div
                className="truncate font-mono text-xs text-fg-secondary"
                title={p.model}
              >
                {p.model}
              </div>
              <div className="flex items-center justify-between text-[11px] text-fg-muted tabular-nums">
                <span>Failures: {p.consecutive_failures}</span>
                <span>{p.configured ? "Configured" : "Standby"}</span>
              </div>
            </div>
          ))}
        </div>
      </Card>

      {/* Recent Triage Stream */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Recent Triage Stream</CardTitle>
            <CardDescription>
              Select any message to inspect reasoning, sanitized preview, and actions.
            </CardDescription>
          </div>
          <Badge variant="neutral" mono>
            {stats.recent_emails.length} rows
          </Badge>
        </CardHeader>

        {loading ? (
          <div className="divide-y divide-border-hairline">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center gap-4 px-5 py-3.5">
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-4 flex-1" />
                <Skeleton className="h-5 w-16" />
                <Skeleton className="h-4 w-12" />
              </div>
            ))}
          </div>
        ) : stats.recent_emails.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={<Terminal className="h-5 w-5" />}
              title="No triaged messages yet"
              description="Run a preset or custom email through the Pipeline Simulator to verify Stage 1 filtering, sanitization, and LLM classification."
              actionLabel="Open Simulator"
              onAction={onOpenSimulator}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left border-collapse">
              <thead>
                <tr className="border-b border-border-hairline bg-canvas/50 text-[11px] font-medium uppercase tracking-wider text-fg-muted">
                  <th className="px-5 py-2.5">Sender</th>
                  <th className="px-4 py-2.5">Subject &amp; Summary</th>
                  <th className="px-4 py-2.5">Stage</th>
                  <th className="px-4 py-2.5">Bucket</th>
                  <th className="px-4 py-2.5">Confidence</th>
                  <th className="px-5 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-hairline text-xs">
                {stats.recent_emails.map((email) => {
                  const meta = BUCKET_META[email.bucket];
                  const pct = Math.round(email.confidence * 100);
                  const isArchived =
                    email.gmail_action.includes("archived") ||
                    email.gmail_action.includes("filtered");
                  return (
                    <tr
                      key={email.id}
                      tabIndex={0}
                      onClick={() => onInspectEmail(email)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onInspectEmail(email);
                        }
                      }}
                      className="group cursor-pointer transition-colors hover:bg-elevated/70 focus:bg-elevated/70 focus:outline-none"
                    >
                      <td className="px-5 py-3 max-w-[180px]">
                        <div className="truncate font-medium text-fg">
                          {formatSenderName(email.sender)}
                        </div>
                      </td>
                      <td className="px-4 py-3 max-w-[320px]">
                        <div className="truncate font-medium text-fg">
                          {email.subject}
                        </div>
                        <div className="mt-0.5 truncate text-fg-muted">
                          {email.summary}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px] text-fg-secondary tabular-nums">
                        {email.stage_resolved === "stage1"
                          ? `S1 · ${email.latency_ms}ms`
                          : `S2 · ${email.llm_provider ?? "llm"}`}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <Badge variant={meta.variant} dot>
                          {meta.label}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <div className="h-1 w-12 overflow-hidden rounded-full bg-elevated">
                            <div
                              className="h-full rounded-full bg-fg-secondary"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <span className="font-mono text-[11px] text-fg-secondary tabular-nums">
                            {pct}%
                          </span>
                        </div>
                      </td>
                      <td className="px-5 py-3 text-right whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5 text-fg-secondary">
                          <span>{isArchived ? "Archived" : "Inbox"}</span>
                          <ChevronRight className="h-3.5 w-3.5 text-fg-muted transition-transform group-hover:translate-x-0.5" />
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
