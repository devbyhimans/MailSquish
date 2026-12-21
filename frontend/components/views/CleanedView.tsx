"use client";

import React, { useMemo, useState } from "react";
import { ChevronRight, Inbox, Search, ShieldCheck } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  SenderAvatar,
  type BadgeVariant,
} from "@/components/ui";
import type { Bucket, ProcessedEmail } from "@/lib/types";

type FilterOption = "all" | Bucket;

const FILTERS: { id: FilterOption; label: string }[] = [
  { id: "useless", label: "Cleaned" },
  { id: "all", label: "All" },
  { id: "urgent", label: "Important" },
  { id: "interesting", label: "Updates" },
  { id: "uncertain", label: "Needs Review" },
];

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

interface CleanedViewProps {
  emails: ProcessedEmail[];
  onMoveEmail: (
    email: ProcessedEmail,
    destination: "inbox" | "cleaned"
  ) => Promise<void>;
  onInspectEmail: (email: ProcessedEmail) => void;
}

export function CleanedView({
  emails,
  onMoveEmail,
  onInspectEmail,
}: CleanedViewProps) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<FilterOption>("useless");
  const [movingId, setMovingId] = useState<string | null>(null);

  const counts = useMemo(() => {
    const map: Record<FilterOption, number> = {
      all: emails.length,
      useless: 0,
      urgent: 0,
      interesting: 0,
      uncertain: 0,
    };
    for (const e of emails) {
      map[e.bucket] += 1;
    }
    return map;
  }, [emails]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return emails.filter((e) => {
      if (filter !== "all" && e.bucket !== filter) return false;
      if (!q) return true;
      return (
        e.sender.toLowerCase().includes(q) ||
        e.subject.toLowerCase().includes(q) ||
        e.summary.toLowerCase().includes(q)
      );
    });
  }, [emails, filter, query]);

  const handleMoveClick = async (
    e: React.MouseEvent,
    email: ProcessedEmail
  ) => {
    e.stopPropagation();
    setMovingId(email.id);
    try {
      await onMoveEmail(email, "inbox");
    } finally {
      setMovingId(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Search & Filter Toolbar */}
      <Card
        padded
        className="flex flex-col md:flex-row md:items-center justify-between gap-3"
      >
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-muted" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by sender or subject..."
            className="precision-input h-9 w-full rounded-lg pl-9 pr-3 text-xs"
          />
        </div>

        <div
          role="tablist"
          aria-label="Filter emails"
          className="flex flex-wrap items-center gap-1 rounded-lg border border-border-hairline bg-canvas p-1"
        >
          {FILTERS.map((f) => {
            const active = filter === f.id;
            return (
              <button
                key={f.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setFilter(f.id)}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-elevated text-fg shadow-sm"
                    : "text-fg-secondary hover:text-fg"
                }`}
              >
                <span>{f.label}</span>
                <span className="text-[10px] text-fg-muted tabular-nums">
                  {counts[f.id]}
                </span>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Email List */}
      <Card>
        {filtered.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={
                query ? (
                  <Search className="h-5 w-5" />
                ) : (
                  <Inbox className="h-5 w-5" />
                )
              }
              title={
                query
                  ? "No matching emails"
                  : filter === "useless"
                    ? "Nothing cleaned yet"
                    : "No emails in this view yet"
              }
              description={
                query
                  ? "Try clearing your search or choosing another filter above."
                  : "Low-priority mail stays neatly under your MailSquish/Cleaned label — never deleted."
              }
              actionLabel={query ? "Clear search" : undefined}
              onAction={query ? () => setQuery("") : undefined}
            />
          </div>
        ) : (
          <div className="divide-y divide-border-hairline">
            {filtered.map((email) => {
              const meta = BUCKET_META[email.bucket];
              const canMoveToInbox =
                email.bucket === "useless" ||
                email.gmail_action === "moved_to_cleaned" ||
                email.gmail_action === "labeled_safe_mode" ||
                email.gmail_action === "archived_ai_filtered";
              return (
                <div
                  key={email.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => onInspectEmail(email)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onInspectEmail(email);
                    }
                  }}
                  className="group flex flex-col sm:flex-row sm:items-center gap-3 px-5 py-3.5 transition-colors hover:bg-elevated/60 focus:bg-elevated/60 focus:outline-none cursor-pointer"
                >
                  <div className="flex w-full sm:w-48 shrink-0 items-center gap-3">
                    <SenderAvatar sender={email.sender} size="sm" />
                    <div className="min-w-0 truncate text-xs font-medium text-fg">
                      {formatSenderName(email.sender)}
                    </div>
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-medium text-fg">
                      {email.subject}
                    </div>
                    <div className="mt-0.5 truncate text-xs text-fg-muted">
                      {email.reason}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2.5">
                    <Badge variant={meta.variant} dot>
                      {meta.label}
                    </Badge>
                    {canMoveToInbox ? (
                      <Button
                        variant="secondary"
                        size="sm"
                        loading={movingId === email.id}
                        onClick={(ev) => void handleMoveClick(ev, email)}
                        className="opacity-100 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100 transition-opacity"
                      >
                        <Inbox className="h-3.5 w-3.5" />
                        Move to Inbox
                      </Button>
                    ) : null}
                    <ChevronRight className="h-3.5 w-3.5 text-fg-muted transition-transform group-hover:translate-x-0.5" />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Reassuring Footnote */}
      <div className="flex items-center gap-2 px-1 text-xs text-fg-muted">
        <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#10B981]" />
        <span>
          MailSquish never deletes your email. Everything here stays safe in
          your <span className="font-medium text-fg-secondary">MailSquish/Cleaned</span> label.
        </span>
      </div>
    </div>
  );
}
