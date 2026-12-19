"use client";

import React from "react";
import { motion } from "motion/react";
import {
  Activity,
  CheckCircle2,
  Filter,
  Inbox,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Zap,
} from "lucide-react";
import { BouncyCard, JellyButton, SquishBadge } from "../jelly";
import type { Bucket, CircuitState, OverviewStats } from "@/lib/types";

const BUCKET_META: Record<
  Bucket,
  { label: string; tone: "coral" | "blueberry" | "mint" | "mango" }
> = {
  urgent: { label: "URGENT", tone: "coral" },
  interesting: { label: "INTERESTING", tone: "blueberry" },
  useless: { label: "AI/FILTERED", tone: "mint" },
  uncertain: { label: "UNCERTAIN", tone: "mango" },
};

const CIRCUIT_TONE: Record<CircuitState, "mint" | "coral" | "mango"> = {
  CLOSED: "mint",
  OPEN: "coral",
  HALF_OPEN: "mango",
};

interface OverviewViewProps {
  stats: OverviewStats;
  onRefresh: () => void;
  onResetRouter: () => void;
  onOpenSimulator: () => void;
}

export function OverviewView({
  stats,
  onRefresh,
  onResetRouter,
  onOpenSimulator,
}: OverviewViewProps) {
  return (
    <div className="space-y-6">
      {/* Top Bento KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <BouncyCard delay={0.02} className="bg-gradient-to-br from-white to-[#F2F1FF]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-extrabold uppercase tracking-wider text-plum/60">
              Stage 1 Hit Rate
            </span>
            <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-mint/25 text-[#0A6E47]">
              <Zap className="h-5 w-5" />
            </span>
          </div>
          <div className="mt-3 font-display text-4xl font-bold text-plum">
            {stats.stage1_hit_rate}%
          </div>
          <p className="mt-1 text-xs font-semibold text-plum/65">
            {stats.stage1_count} deterministic / {stats.stage2_count} LLM calls
          </p>
        </BouncyCard>

        <BouncyCard delay={0.06} className="bg-gradient-to-br from-white to-[#FFF0F4]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-extrabold uppercase tracking-wider text-plum/60">
              Emails Rescued
            </span>
            <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-coral/20 text-[#A81D40]">
              <Sparkles className="h-5 w-5" />
            </span>
          </div>
          <div className="mt-3 font-display text-4xl font-bold text-plum">
            {stats.rescued_count}
          </div>
          <p className="mt-1 text-xs font-semibold text-plum/65">
            Urgent &amp; interesting kept in INBOX
          </p>
        </BouncyCard>

        <BouncyCard delay={0.1} className="bg-gradient-to-br from-white to-[#E9FDF4]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-extrabold uppercase tracking-wider text-plum/60">
              Safely Filtered
            </span>
            <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-mint/25 text-[#0A6E47]">
              <Filter className="h-5 w-5" />
            </span>
          </div>
          <div className="mt-3 font-display text-4xl font-bold text-plum">
            {stats.filtered_count}
          </div>
          <p className="mt-1 text-xs font-semibold text-plum/65">
            Labeled AI/Filtered (never deleted)
          </p>
        </BouncyCard>

        <BouncyCard delay={0.14} className="bg-gradient-to-br from-white to-[#FFF7E8]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-extrabold uppercase tracking-wider text-plum/60">
              Queue Health
            </span>
            <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-mango/30 text-[#8F5200]">
              <Inbox className="h-5 w-5" />
            </span>
          </div>
          <div className="mt-3 font-display text-4xl font-bold text-plum">
            {stats.pending_jobs}
          </div>
          <p className="mt-1 text-xs font-semibold text-plum/65">
            Pending jobs · {stats.dlq_jobs} in DLQ
          </p>
        </BouncyCard>
      </div>

      {/* Stage 1 vs Stage 2 Progress Bar + LLM Router Health */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
        <BouncyCard delay={0.16} className="lg:col-span-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Activity className="h-5 w-5 text-blueberry" />
              <h2 className="font-display text-xl font-bold text-plum">
                LLM Router Circuit Breakers
              </h2>
            </div>
            <div className="flex items-center gap-2">
              <JellyButton variant="cream" size="sm" onClick={onRefresh}>
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </JellyButton>
              <JellyButton variant="mango" size="sm" onClick={onResetRouter}>
                Reset Circuits
              </JellyButton>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
            {stats.providers.map((p) => (
              <div
                key={p.provider}
                className="rounded-2xl border-2 border-plum/10 bg-white/80 p-3.5 flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-display text-base font-bold capitalize text-plum">
                    {p.provider}
                  </span>
                  <SquishBadge tone={CIRCUIT_TONE[p.state]} pulse>
                    {p.state}
                  </SquishBadge>
                </div>
                <div className="text-[11px] font-bold text-plum/60 truncate" title={p.model}>
                  {p.model}
                </div>
                <div className="flex items-center justify-between text-[11px] font-semibold text-plum/55">
                  <span>Failures: {p.consecutive_failures}</span>
                  <span>{p.configured ? "Key Set" : "Demo Mode"}</span>
                </div>
              </div>
            ))}
          </div>
        </BouncyCard>

        <BouncyCard delay={0.2} className="lg:col-span-2 flex flex-col justify-between">
          <div>
            <h2 className="font-display text-xl font-bold text-plum">
              Pipeline Efficiency
            </h2>
            <p className="mt-1 text-xs font-semibold text-plum/65">
              Zero-cost deterministic Stage 1 rules protect your free-tier LLM quota.
            </p>

            <div className="mt-4 space-y-3">
              <div>
                <div className="flex justify-between text-xs font-extrabold mb-1">
                  <span>Stage 1 (0 LLM Calls)</span>
                  <span>{stats.stage1_count}</span>
                </div>
                <div className="h-3.5 rounded-full bg-plum/10 overflow-hidden">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${stats.stage1_hit_rate}%` }}
                    transition={{ type: "spring", stiffness: 200, damping: 24 }}
                    className="h-full rounded-full bg-gradient-to-r from-[#2EE59D] to-[#1AD188]"
                  />
                </div>
              </div>
              <div>
                <div className="flex justify-between text-xs font-extrabold mb-1">
                  <span>Stage 2 (Prompt-Safe LLM)</span>
                  <span>{stats.stage2_count}</span>
                </div>
                <div className="h-3.5 rounded-full bg-plum/10 overflow-hidden">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{
                      width: `${
                        stats.total_processed > 0
                          ? Math.round((stats.stage2_count / stats.total_processed) * 100)
                          : 0
                      }%`,
                    }}
                    transition={{ type: "spring", stiffness: 200, damping: 24 }}
                    className="h-full rounded-full bg-gradient-to-r from-[#8A83FF] to-[#6C63FF]"
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="mt-5">
            <JellyButton variant="coral" size="md" className="w-full" onClick={onOpenSimulator}>
              <Sparkles className="h-4 w-4" />
              Try Email Simulator
            </JellyButton>
          </div>
        </BouncyCard>
      </div>

      {/* Recent Processed Emails Feed */}
      <BouncyCard delay={0.24}>
        <div className="flex items-center justify-between gap-3 mb-4">
          <h2 className="font-display text-xl font-bold text-plum">
            Recent Triage Feed
          </h2>
          <SquishBadge tone="plum">
            {stats.recent_emails.length} processed
          </SquishBadge>
        </div>

        {stats.recent_emails.length === 0 ? (
          <div className="rounded-2xl border-2 border-dashed border-plum/15 bg-white/50 p-8 text-center">
            <ShieldAlert className="h-8 w-8 mx-auto text-blueberry/70 mb-2" />
            <p className="font-display text-lg font-bold text-plum">
              Your inbox queue is squeaky clean!
            </p>
            <p className="text-sm text-plum/65 mt-1">
              Open the Interactive Email Simulator and squish a preset email through the real pipeline.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {stats.recent_emails.map((email) => {
              const meta = BUCKET_META[email.bucket];
              return (
                <motion.div
                  key={email.id}
                  layout
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="rounded-2xl border-2 border-plum/8 bg-white/90 p-4 flex flex-col md:flex-row md:items-center justify-between gap-3"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <SquishBadge tone={meta.tone}>{meta.label}</SquishBadge>
                      <SquishBadge tone="plum">
                        {email.stage_resolved.toUpperCase()}
                      </SquishBadge>
                      <span className="text-xs font-bold text-plum/55">
                        {Math.round(email.confidence * 100)}% conf · {email.latency_ms}ms
                      </span>
                      {email.llm_provider ? (
                        <span className="text-xs font-bold text-blueberry">
                          via {email.llm_provider}
                        </span>
                      ) : null}
                    </div>
                    <h3 className="mt-1.5 font-display text-base font-bold text-plum truncate">
                      {email.subject}
                    </h3>
                    <p className="text-xs font-bold text-plum/55 truncate">
                      {email.sender}
                    </p>
                    <p className="mt-1 text-sm text-plum/80">{email.summary}</p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="inline-flex items-center gap-1 rounded-full bg-cream px-3 py-1 text-xs font-bold text-plum/70 border border-plum/10">
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#10A86B]" />
                      {email.gmail_action}
                    </span>
                  </div>
                </motion.div>
              );
            })}
          </div>
        )}
      </BouncyCard>
    </div>
  );
}
