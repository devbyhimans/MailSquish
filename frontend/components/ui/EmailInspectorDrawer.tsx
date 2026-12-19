"use client";

import React, { useState } from "react";
import { Archive, Ban, Clock, Cpu, ShieldCheck, Sparkles } from "lucide-react";
import { Drawer } from "./Drawer";
import { Badge, type BadgeVariant } from "./Badge";
import { Button } from "./Button";
import type { Bucket, ProcessedEmail } from "@/lib/types";

const BUCKET_BADGE: Record<Bucket, { label: string; variant: BadgeVariant }> = {
  urgent: { label: "Urgent", variant: "urgent" },
  interesting: { label: "Interesting", variant: "interesting" },
  useless: { label: "Filtered", variant: "neutral" },
  uncertain: { label: "Uncertain", variant: "uncertain" },
};

function extractEmail(sender: string): string {
  const match = sender.match(/<([^>]+)>/);
  return (match ? match[1] : sender).trim().toLowerCase();
}

export interface EmailInspectorDrawerProps {
  email: ProcessedEmail | null;
  onClose: () => void;
  onRescue: (processedId: string) => Promise<void>;
  onMuteSender: (senderEmail: string) => Promise<void>;
}

export function EmailInspectorDrawer({
  email,
  onClose,
  onRescue,
  onMuteSender,
}: EmailInspectorDrawerProps) {
  const [busyAction, setBusyAction] = useState<"rescue" | "mute" | null>(null);

  const handleRescue = async () => {
    if (!email) return;
    setBusyAction("rescue");
    try {
      await onRescue(email.id);
      onClose();
    } finally {
      setBusyAction(null);
    }
  };

  const handleMute = async () => {
    if (!email) return;
    setBusyAction("mute");
    try {
      await onMuteSender(extractEmail(email.sender));
      onClose();
    } finally {
      setBusyAction(null);
    }
  };

  const meta = email ? BUCKET_BADGE[email.bucket] : null;
  const pct = email ? Math.round(email.confidence * 100) : 0;

  return (
    <Drawer
      open={Boolean(email)}
      onClose={onClose}
      title={email ? email.subject : "Email Inspector"}
      subtitle={email ? email.sender : undefined}
      footer={
        email ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              variant="secondary"
              size="sm"
              loading={busyAction === "mute"}
              disabled={busyAction !== null}
              onClick={handleMute}
            >
              <Ban className="h-3.5 w-3.5" />
              Mute Sender
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={busyAction === "rescue"}
              disabled={busyAction !== null}
              onClick={handleRescue}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Rescue to VIP
            </Button>
          </div>
        ) : null
      }
    >
      {email && meta ? (
        <div className="space-y-5">
          {/* Status Row */}
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={meta.variant} dot>
              {meta.label}
            </Badge>
            <Badge variant="neutral" mono>
              {email.stage_resolved === "stage1" ? "Stage 1" : "Stage 2"}
            </Badge>
            {email.llm_provider ? (
              <Badge variant="indigo" mono>
                {email.llm_provider}
              </Badge>
            ) : null}
            {email.user_override ? (
              <Badge variant="healthy" mono>
                override: {email.user_override}
              </Badge>
            ) : null}
          </div>

          {/* Confidence Meter */}
          <div className="rounded-lg border border-border-hairline bg-canvas p-3.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-fg-secondary">Confidence</span>
              <span className="font-mono font-medium text-fg tabular-nums">
                {pct}%
              </span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-elevated">
              <div
                className="h-full rounded-full bg-[#6366F1] transition-all duration-200"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>

          {/* AI Summary */}
          <section className="space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              <Sparkles className="h-3.5 w-3.5" />
              Summary
            </div>
            <p className="text-sm leading-relaxed text-fg">{email.summary}</p>
          </section>

          {/* Classification Reason */}
          <section className="space-y-1.5">
            <div className="text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              Classification Reason
            </div>
            <div className="rounded-lg border border-border-hairline bg-canvas p-3 text-xs leading-relaxed text-fg-secondary">
              {email.reason}
            </div>
          </section>

          {/* Sanitized Snippet */}
          <section className="space-y-1.5">
            <div className="text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              Sanitized Preview
            </div>
            <div className="rounded-lg border border-border-hairline bg-canvas p-3 font-mono text-xs leading-relaxed text-fg-secondary whitespace-pre-wrap break-words">
              {email.snippet || "No preview text available."}
            </div>
          </section>

          {/* Telemetry Metadata */}
          <section className="grid grid-cols-2 gap-3 pt-1">
            <div className="rounded-lg border border-border-hairline bg-canvas p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-fg-muted">
                <Clock className="h-3 w-3" />
                Latency
              </div>
              <div className="mt-1 font-mono text-sm font-medium text-fg tabular-nums">
                {email.latency_ms}ms
              </div>
            </div>
            <div className="rounded-lg border border-border-hairline bg-canvas p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-fg-muted">
                <Archive className="h-3 w-3" />
                Gmail Action
              </div>
              <div className="mt-1 truncate font-mono text-xs font-medium text-fg">
                {email.gmail_action}
              </div>
            </div>
            <div className="col-span-2 rounded-lg border border-border-hairline bg-canvas p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-fg-muted">
                <Cpu className="h-3 w-3" />
                Message ID
              </div>
              <div className="mt-1 truncate font-mono text-xs text-fg-secondary">
                {email.gmail_message_id}
              </div>
            </div>
          </section>
        </div>
      ) : null}
    </Drawer>
  );
}
