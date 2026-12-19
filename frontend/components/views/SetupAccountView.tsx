"use client";

import React from "react";
import {
  ArrowRight,
  Bot,
  Check,
  Clock,
  LogOut,
  Mail,
  ShieldCheck,
  SlidersHorizontal,
  UserCheck,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui";
import type { AuthUser } from "@/lib/types";

function formatWatchCountdown(expiresAt: string | null): string {
  if (!expiresAt) return "Not registered";
  const ms = new Date(expiresAt).getTime() - Date.now();
  if (Number.isNaN(ms)) return "Unknown";
  if (ms <= 0) return "Renewal due";
  const totalHours = Math.floor(ms / (1000 * 60 * 60));
  const days = Math.floor(totalHours / 24);
  const hours = totalHours % 24;
  return days > 0 ? `${days}d ${hours}h remaining` : `${hours}h remaining`;
}

interface SetupAccountViewProps {
  user: AuthUser;
  hasInterests: boolean;
  signingOut?: boolean;
  onOpenBrain: () => void;
  onOpenSimulator: () => void;
  onSignOut: () => Promise<void>;
}

export function SetupAccountView({
  user,
  hasInterests,
  signingOut = false,
  onOpenBrain,
  onOpenSimulator,
  onSignOut,
}: SetupAccountViewProps) {
  const steps = [
    {
      number: 1,
      title: "Connect Google Account",
      description:
        "Grant read/modify access via OAuth 2.0 (AES-256-GCM encrypted at rest; never requests delete scope). During private beta, click Advanced → Go to MailSquish if Google displays an unverified app notice.",
      done: user.gmail_connected,
      badge: user.gmail_connected ? "Connected" : "Pending",
      icon: <Mail className="h-4 w-4" />,
      actionLabel: "Test Pipeline",
      onAction: onOpenSimulator,
    },
    {
      number: 2,
      title: "Configure Interest Brain",
      description:
        "Write your plain-English priorities and add deterministic VIP / Mute rules cached in Redis for zero-cost Stage 1 triage.",
      done: hasInterests,
      badge: hasInterests ? "Configured" : "Pending",
      icon: <SlidersHorizontal className="h-4 w-4" />,
      actionLabel: "Edit Interests",
      onAction: onOpenBrain,
    },
    {
      number: 3,
      title: "Link Telegram Bot",
      description:
        "Wire /webhooks/telegram with TELEGRAM_WEBHOOK_SECRET to receive urgent alerts with one-tap Always VIP, Mute Sender, and Wrong Bucket feedback buttons.",
      done: user.telegram_connected,
      badge: user.telegram_connected ? "Connected" : "Optional",
      icon: <Bot className="h-4 w-4" />,
      actionLabel: undefined,
      onAction: undefined,
    },
  ];

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left: 3-Step Connection Checklist */}
      <Card className="lg:col-span-7">
        <CardHeader>
          <div>
            <CardTitle>Connection Checklist</CardTitle>
            <CardDescription>
              Live integration status for your MailSquish workspace.
            </CardDescription>
          </div>
          <Badge variant="healthy" dot>
            Zero Deletes
          </Badge>
        </CardHeader>

        <CardContent className="divide-y divide-border-hairline p-0">
          {steps.map((step) => (
            <div key={step.number} className="flex gap-4 px-5 py-4">
              <div
                className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border font-mono text-xs font-medium ${
                  step.done
                    ? "border-[#10B981]/35 bg-[#10B981]/12 text-[#10B981]"
                    : "border-border-hairline bg-canvas text-fg-secondary"
                }`}
              >
                {step.done ? <Check className="h-3.5 w-3.5" /> : step.number}
              </div>
              <div className="min-w-0 flex-1 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-medium text-fg">
                    <span className="text-fg-muted">{step.icon}</span>
                    {step.title}
                  </div>
                  <Badge variant={step.done ? "healthy" : "neutral"} mono>
                    {step.badge}
                  </Badge>
                </div>
                <p className="text-xs leading-relaxed text-fg-secondary">
                  {step.description}
                </p>
                {step.actionLabel && step.onAction ? (
                  <div className="pt-0.5">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={step.onAction}
                      className="px-0 text-[#6366F1] dark:text-[#818CF8] hover:bg-transparent hover:text-[#4F46E5] dark:hover:text-[#A5B4FC]"
                    >
                      {step.actionLabel}
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ) : null}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Right: Account & Google Session Card */}
      <Card className="lg:col-span-5">
        <CardHeader>
          <div>
            <CardTitle>Account &amp; Session</CardTitle>
            <CardDescription>
              Signed HttpOnly cookie session managed by FastAPI.
            </CardDescription>
          </div>
          <Badge variant="healthy" dot mono>
            Active
          </Badge>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="flex items-start gap-3 rounded-lg border border-border-hairline bg-canvas p-4">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#10B981]/30 bg-[#10B981]/12 text-[#10B981]">
              <UserCheck className="h-4 w-4" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-fg">
                {user.display_name || "MailSquish User"}
              </p>
              <p className="truncate font-mono text-xs text-fg-secondary">
                {user.email}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2.5 text-xs">
            <div className="flex items-center justify-between rounded-lg border border-border-hairline bg-canvas px-3.5 py-2.5">
              <span className="flex items-center gap-2 text-fg-secondary">
                <Mail className="h-3.5 w-3.5 text-fg-muted" />
                Gmail OAuth
              </span>
              <Badge variant={user.gmail_connected ? "healthy" : "uncertain"} mono>
                {user.gmail_connected ? "Connected" : "Demo / Unlinked"}
              </Badge>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-border-hairline bg-canvas px-3.5 py-2.5">
              <span className="flex items-center gap-2 text-fg-secondary">
                <Clock className="h-3.5 w-3.5 text-fg-muted" />
                Gmail Watch
              </span>
              <span className="font-mono text-[11px] text-fg tabular-nums">
                {formatWatchCountdown(user.watch_expires_at)}
              </span>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-border-hairline bg-canvas px-3.5 py-2.5">
              <span className="flex items-center gap-2 text-fg-secondary">
                <Bot className="h-3.5 w-3.5 text-fg-muted" />
                Telegram Alerts
              </span>
              <Badge variant={user.telegram_connected ? "healthy" : "neutral"} mono>
                {user.telegram_connected ? "Linked" : "Not Linked"}
              </Badge>
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 border-t border-border-hairline pt-4">
            <span className="inline-flex items-center gap-1.5 text-[11px] text-fg-muted">
              <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
              HttpOnly · AES-256-GCM
            </span>
            <Button
              variant="secondary"
              size="sm"
              loading={signingOut}
              onClick={() => void onSignOut()}
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
