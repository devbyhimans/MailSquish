"use client";

import React, { useMemo, useState } from "react";
import {
  ChevronRight,
  Inbox,
  Search,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  type BadgeVariant,
} from "@/components/ui";
import type { Bucket, ProcessedEmail } from "@/lib/types";

type FilterOption = "all" | Bucket;

const FILTERS: { id: FilterOption; label: string }[] = [
  { id: "all", label: "All" },
  { id: "useless", label: "Filtered" },
  { id: "urgent", label: "Urgent" },
  { id: "interesting", label: "Interesting" },
  { id: "uncertain", label: "Uncertain" },
];

const BUCKET_META: Record<Bucket, { label: string; variant: BadgeVariant }> = {
  urgent: { label: "Urgent", variant: "urgent" },
  interesting: { label: "Interesting", variant: "interesting" },
  useless: { label: "Filtered", variant: "neutral" },
  uncertain: { label: "Uncertain", variant: "uncertain" },
};

interface DigestWizardViewProps {
  emails: ProcessedEmail[];
  onRescue: (processedId: string) => Promise<void>;
  onInspectEmail: (email: ProcessedEmail) => void;
  onOpenSimulator: () => void;
}

export function DigestWizardView({
  emails,
  onRescue,
  onInspectEmail,
  onOpenSimulator,
}: DigestWizardViewProps) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<FilterOption>("useless");
  const [rescuingId, setRescuingId] = useState<string | null>(null);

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

  const handleRescueClick = async (
    e: React.MouseEvent,
    processedId: string
  ) => {
    e.stopPropagation();
    setRescuingId(processedId);
    try {
      await onRescue(processedId);
    } finally {
      setRescuingId(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Filter & Search Toolbar */}
      <Card padded className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-muted" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by sender, subject, or summary..."
            className="precision-input h-9 w-full rounded-lg pl-9 pr-3 text-xs"
          />
        </div>

        <div
          role="tablist"
          aria-label="Filter digest by bucket"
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
                <span className="font-mono text-[10px] text-fg-muted tabular-nums">
                  {counts[f.id]}
                </span>
              </button>
            );
          })}
        </div>
      </Card>

      {/* Audit Table */}
      <Card>
        {filtered.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={query ? <Search className="h-5 w-5" /> : <Inbox className="h-5 w-5" />}
              title={
                query
                  ? "No matching emails"
                  : filter === "useless"
                    ? "No filtered emails in audit log"
                    : "No emails in this bucket yet"
              }
              description={
                query
                  ? "Try clearing your search query or switching bucket filters."
                  : "Emails labeled AI/Filtered are safely archived and never deleted. Run the Simulator to inspect how filtering behaves."
              }
              actionLabel={query ? "Clear Search" : "Open Simulator"}
              onAction={query ? () => setQuery("") : onOpenSimulator}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left border-collapse">
              <thead>
                <tr className="border-b border-border-hairline bg-canvas/50 text-[11px] font-medium uppercase tracking-wider text-fg-muted">
                  <th className="px-5 py-2.5">Sender</th>
                  <th className="px-4 py-2.5">Subject &amp; Reason</th>
                  <th className="px-4 py-2.5">Bucket</th>
                  <th className="px-4 py-2.5">Stage</th>
                  <th className="px-4 py-2.5">Conf</th>
                  <th className="px-5 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-hairline text-xs">
                {filtered.map((email) => {
                  const meta = BUCKET_META[email.bucket];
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
                      <td className="px-5 py-3 max-w-[190px]">
                        <div className="truncate font-mono text-[11px] text-fg">
                          {email.sender}
                        </div>
                      </td>
                      <td className="px-4 py-3 max-w-[320px]">
                        <div className="truncate font-medium text-fg">
                          {email.subject}
                        </div>
                        <div className="mt-0.5 truncate text-fg-muted">
                          {email.reason}
                        </div>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <Badge variant={meta.variant} dot>
                          {meta.label}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px] text-fg-secondary">
                        {email.stage_resolved.toUpperCase()}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px] text-fg-secondary tabular-nums">
                        {Math.round(email.confidence * 100)}%
                      </td>
                      <td className="px-5 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-2">
                          <Button
                            variant="secondary"
                            size="sm"
                            loading={rescuingId === email.id}
                            onClick={(ev) => void handleRescueClick(ev, email.id)}
                            className="opacity-100 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100 transition-opacity"
                          >
                            <ShieldCheck className="h-3.5 w-3.5" />
                            Rescue to VIP
                          </Button>
                          <ChevronRight className="h-3.5 w-3.5 text-fg-muted transition-transform group-hover:translate-x-0.5" />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Safe Archiving Guarantee Footnote */}
      <div className="flex items-center gap-2 text-xs text-fg-muted px-1">
        <Terminal className="h-3.5 w-3.5 shrink-0" />
        <span>
          MailSquish never calls <code className="font-mono text-fg-secondary">messages.delete</code>. Filtered mail is only labeled <code className="font-mono text-fg-secondary">AI/Filtered</code> and archived from Inbox.
        </span>
      </div>
    </div>
  );
}
