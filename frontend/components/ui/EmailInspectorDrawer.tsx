"use client";

import React, { useState } from "react";
import {
  Archive,
  Check,
  ExternalLink,
  Inbox,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { Drawer } from "./Drawer";
import { Badge, type BadgeVariant } from "./Badge";
import { Button } from "./Button";
import { SenderAvatar } from "./SenderAvatar";
import type { Bucket, ProcessedEmail, RuleAction } from "@/lib/types";

const BUCKET_META: Record<Bucket, { label: string; variant: BadgeVariant }> = {
  urgent: { label: "Important", variant: "urgent" },
  interesting: { label: "Updates", variant: "interesting" },
  useless: { label: "Skipped", variant: "neutral" },
  uncertain: { label: "Needs Review", variant: "uncertain" },
};

const PRIORITY_OPTIONS: {
  action: RuleAction;
  title: string;
  hint: string;
}[] = [
  {
    action: "super_important",
    title: "Super Important",
    hint: "Instant alert, breaks Quiet Hours",
  },
  {
    action: "keep_inbox",
    title: "Keep in Inbox",
    hint: "Never moved out of Inbox",
  },
  {
    action: "daily_summary",
    title: "Daily Summary",
    hint: "Saved quietly for your Brief",
  },
  {
    action: "always_skip",
    title: "Always Skip",
    hint: "Sent to MailSquish/Cleaned",
  },
];

function extractEmail(sender: string): string {
  const match = sender.match(/<([^>]+)>/);
  return (match ? match[1] : sender).trim().toLowerCase();
}

export interface EmailInspectorDrawerProps {
  email: ProcessedEmail | null;
  onClose: () => void;
  onMoveEmail: (email: ProcessedEmail, destination: "inbox" | "cleaned") => Promise<void>;
  onSetSenderPriority: (
    senderEmail: string,
    action: RuleAction,
    senderName: string
  ) => Promise<void>;
}

export function EmailInspectorDrawer({
  email,
  onClose,
  onMoveEmail,
  onSetSenderPriority,
}: EmailInspectorDrawerProps) {
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const isInCleaned =
    email != null &&
    (email.gmail_action === "moved_to_cleaned" ||
      email.gmail_action === "labeled_safe_mode" ||
      email.gmail_action === "archived_ai_filtered" ||
      email.bucket === "useless");

  const handleMove = async () => {
    if (!email) return;
    const dest = isInCleaned ? "inbox" : "cleaned";
    setBusyAction("move");
    try {
      await onMoveEmail(email, dest);
      onClose();
    } finally {
      setBusyAction(null);
    }
  };

  const handlePriority = async (action: RuleAction) => {
    if (!email) return;
    setBusyAction(action);
    try {
      const addr = extractEmail(email.sender);
      const name = email.sender.includes("<")
        ? email.sender.split("<")[0].trim()
        : addr;
      await onSetSenderPriority(addr, action, name);
    } finally {
      setBusyAction(null);
    }
  };

  const meta = email ? BUCKET_META[email.bucket] : null;
  const bullets =
    email && email.summary_bullets && email.summary_bullets.length > 0
      ? email.summary_bullets
      : email
        ? [email.summary]
        : [];
  const gmailUrl = email
    ? `https://mail.google.com/mail/u/0/#all/${encodeURIComponent(email.gmail_message_id)}`
    : "#";

  return (
    <Drawer
      open={Boolean(email)}
      onClose={onClose}
      title={email ? email.subject : "Email details"}
      subtitle={email ? email.sender : undefined}
      footer={
        email ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <a
              href={gmailUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-hairline bg-surface px-3 text-xs font-medium text-fg transition-colors hover:border-border-hover hover:bg-elevated"
            >
              <span>Open in Gmail</span>
              <ExternalLink className="h-3.5 w-3.5 text-fg-muted" />
            </a>
            <Button
              variant={isInCleaned ? "primary" : "secondary"}
              size="sm"
              loading={busyAction === "move"}
              disabled={busyAction !== null}
              onClick={() => void handleMove()}
            >
              {isInCleaned ? (
                <>
                  <Inbox className="h-3.5 w-3.5" />
                  Move to Inbox
                </>
              ) : (
                <>
                  <Archive className="h-3.5 w-3.5" />
                  Move to Cleaned
                </>
              )}
            </Button>
          </div>
        ) : null
      }
    >
      {email && meta ? (
        <div className="space-y-5">
          {/* Sender Strip */}
          <div className="flex items-center gap-3 rounded-xl border border-border-hairline bg-canvas/70 px-3.5 py-2.5">
            <SenderAvatar sender={email.sender} />
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-semibold text-fg">
                {email.sender.includes("<")
                  ? email.sender.split("<")[0].trim().replace(/^"|"$/g, "")
                  : email.sender}
              </p>
              <p className="truncate text-[11px] text-fg-muted">
                {extractEmail(email.sender)}
              </p>
            </div>
          </div>

          {/* Status Pills */}
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={meta.variant} dot>
              {meta.label}
            </Badge>
            {email.action_needed ? (
              <Badge variant="uncertain">{email.action_needed}</Badge>
            ) : null}
            {email.gmail_action === "labeled_safe_mode" ? (
              <Badge variant="neutral">Kept in Inbox (Safe Mode)</Badge>
            ) : null}
          </div>

          {/* Summary Bullets */}
          <section className="space-y-2">
            <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              <Sparkles className="h-3.5 w-3.5" />
              Quick Summary
            </div>
            <div className="rounded-lg border border-border-hairline bg-canvas p-3.5 space-y-2">
              {bullets.map((bullet, idx) => (
                <p
                  key={idx}
                  className="flex items-start gap-2 text-sm leading-relaxed text-fg"
                >
                  <span
                    className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#635BFF] dark:bg-[#8E88FF]"
                    aria-hidden="true"
                  />
                  <span>{bullet}</span>
                </p>
              ))}
            </div>
          </section>

          {/* Plain-English Reason */}
          <section className="space-y-1.5">
            <div className="text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              Why it was sorted here
            </div>
            <p className="rounded-lg border border-border-hairline bg-canvas p-3 text-xs leading-relaxed text-fg-secondary">
              {email.reason}
            </p>
          </section>

          {/* Preview Snippet */}
          {email.snippet ? (
            <section className="space-y-1.5">
              <div className="text-[11px] font-medium uppercase tracking-wider text-fg-muted">
                Preview
              </div>
              <div className="rounded-lg border border-border-hairline bg-canvas p-3 text-xs leading-relaxed text-fg-secondary whitespace-pre-wrap break-words">
                {email.snippet}
              </div>
            </section>
          ) : null}

          {/* 4-Option Sender Priority Selector */}
          <section className="space-y-2 pt-1">
            <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-fg-muted">
              <UserCheck className="h-3.5 w-3.5" />
              How should we treat this sender?
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {PRIORITY_OPTIONS.map((opt) => {
                const isSelected = email.user_override === opt.action;
                return (
                  <button
                    key={opt.action}
                    type="button"
                    disabled={busyAction !== null}
                    onClick={() => void handlePriority(opt.action)}
                    className={`flex flex-col items-start rounded-lg border px-3 py-2.5 text-left transition-colors cursor-pointer disabled:opacity-60 ${
                      isSelected
                        ? "border-[#635BFF]/40 bg-[#635BFF]/10"
                        : "border-border-hairline bg-canvas hover:border-border-hover hover:bg-elevated/60"
                    }`}
                  >
                    <span className="flex w-full items-center justify-between text-xs font-medium text-fg">
                      <span>{opt.title}</span>
                      {busyAction === opt.action || isSelected ? (
                        <Check className="h-3.5 w-3.5 text-[#635BFF] dark:text-[#8E88FF]" />
                      ) : null}
                    </span>
                    <span className="mt-0.5 text-[11px] text-fg-muted">
                      {opt.hint}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        </div>
      ) : null}
    </Drawer>
  );
}
