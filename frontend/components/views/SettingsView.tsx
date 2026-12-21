"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  BellRing,
  Bot,
  Check,
  ExternalLink,
  LogOut,
  Mail,
  Moon,
  PauseCircle,
  PlayCircle,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Switch,
  useToast,
} from "@/components/ui";
import { api, authApi } from "@/lib/api";
import type { AuthUser, PauseMode, UserSettingsUpdate } from "@/lib/types";

const HOURS = Array.from({ length: 24 }, (_, i) => i);

const TIMEZONES = [
  "Asia/Kolkata",
  "UTC",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Australia/Sydney",
];

function formatHour(hour: number): string {
  const h = ((hour % 24) + 24) % 24;
  if (h === 0) return "12:00 AM";
  if (h === 12) return "12:00 PM";
  return h < 12 ? `${h}:00 AM` : `${h - 12}:00 PM`;
}

interface SettingsViewProps {
  user: AuthUser;
  isPaused: boolean;
  signingOut?: boolean;
  onSaveSettings: (payload: UserSettingsUpdate) => Promise<void>;
  onPause: (mode: PauseMode) => Promise<void>;
  onOpenPriorities: () => void;
  onSignOut: () => Promise<void>;
}

export function SettingsView({
  user,
  isPaused,
  signingOut = false,
  onSaveSettings,
  onPause,
  onOpenPriorities,
  onSignOut,
}: SettingsViewProps) {
  const { push } = useToast();
  const [linkingTg, setLinkingTg] = useState(false);
  const [savingKey, setSavingKey] = useState<string | null>(null);

  const [safeMode, setSafeMode] = useState(user.safe_mode);
  const [digestEnabled, setDigestEnabled] = useState(user.digest_enabled);
  const [digestHour, setDigestHour] = useState(user.digest_hour);
  const [timezone, setTimezone] = useState(user.user_timezone);
  const [quietEnabled, setQuietEnabled] = useState(user.quiet_hours_enabled);
  const [quietStart, setQuietStart] = useState(user.quiet_start_hour);
  const [quietEnd, setQuietEnd] = useState(user.quiet_end_hour);

  useEffect(() => {
    setSafeMode(user.safe_mode);
    setDigestEnabled(user.digest_enabled);
    setDigestHour(user.digest_hour);
    setTimezone(user.user_timezone);
    setQuietEnabled(user.quiet_hours_enabled);
    setQuietStart(user.quiet_start_hour);
    setQuietEnd(user.quiet_end_hour);
  }, [user]);

  const timezoneOptions = TIMEZONES.includes(timezone)
    ? TIMEZONES
    : [timezone, ...TIMEZONES];

  const handleQuickSave = async (
    key: string,
    payload: UserSettingsUpdate,
    toastTitle: string
  ) => {
    setSavingKey(key);
    try {
      await onSaveSettings(payload);
      push({ tone: "success", title: toastTitle });
    } catch (err) {
      push({
        tone: "error",
        title: "Could not update setting",
        description: err instanceof Error ? err.message : "Please try again.",
      });
    } finally {
      setSavingKey(null);
    }
  };

  const handleConnectGoogle = () => {
    window.location.href = authApi.googleLoginUrl();
  };

  const handleLinkTelegram = async () => {
    setLinkingTg(true);
    try {
      const data = await api.getTelegramLinkUrl();
      window.open(data.url, "_blank", "noopener,noreferrer");
      push({
        tone: "info",
        title: `Opened @${data.bot_username}`,
        description: "Tap Start in Telegram to finish connecting.",
      });
    } catch (err) {
      push({
        tone: "error",
        title: "Could not open Telegram",
        description:
          err instanceof Error ? err.message : "Telegram is not available yet.",
      });
    } finally {
      setLinkingTg(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Safety & Protection */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Safety &amp; protection</CardTitle>
            <CardDescription>
              MailSquish never deletes your emails. Choose whether low-priority
              mail stays visible or moves out of your Inbox automatically.
            </CardDescription>
          </div>
          <Badge variant={safeMode ? "healthy" : "interesting"} dot>
            {safeMode ? "Safe Mode" : "Auto-Clean"}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-start justify-between gap-4 rounded-lg border border-border-hairline bg-canvas p-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2 text-sm font-medium text-fg">
                <ShieldCheck className="h-4 w-4 text-[#10B981]" />
                Safe Mode (Review first)
              </div>
              <p className="text-xs leading-relaxed text-fg-secondary">
                {safeMode
                  ? "Low-priority emails only receive the MailSquish/Cleaned label and remain right inside your Inbox until you're comfortable turning this off."
                  : "Low-priority emails receive the MailSquish/Cleaned label and are moved out of your Inbox automatically."}
              </p>
            </div>
            <Switch
              checked={safeMode}
              onChange={(next) => {
                setSafeMode(next);
                void handleQuickSave(
                  "safe_mode",
                  { safe_mode: next },
                  next ? "Safe Mode turned on" : "Auto-Clean turned on"
                );
              }}
            />
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-border-hairline bg-canvas p-4">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-sm font-medium text-fg">
                {isPaused ? (
                  <PauseCircle className="h-4 w-4 text-[#F59E0B]" />
                ) : (
                  <PlayCircle className="h-4 w-4 text-[#10B981]" />
                )}
                {isPaused ? "Inbox sorting is paused" : "Inbox sorting is on"}
              </div>
              <p className="text-xs text-fg-secondary">
                {isPaused
                  ? user.paused_until
                    ? `Resumes automatically around ${new Date(user.paused_until).toLocaleString()}.`
                    : "Paused until you turn it back on."
                  : "Pause anytime for a break — incoming mail will stay untouched."}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {isPaused ? (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => void onPause("resume")}
                >
                  Resume
                </Button>
              ) : (
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void onPause("1h")}
                  >
                    Pause 1 hour
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void onPause("tomorrow")}
                  >
                    Until tomorrow
                  </Button>
                </>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Daily Brief & Quiet Hours */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <BellRing className="h-4 w-4 text-[#818CF8]" />
                Daily Brief
              </CardTitle>
              <CardDescription>
                One calm summary each day with your Updates and Cleaned count.
              </CardDescription>
            </div>
            <Switch
              checked={digestEnabled}
              onChange={(next) => {
                setDigestEnabled(next);
                void handleQuickSave(
                  "digest_enabled",
                  { digest_enabled: next },
                  next ? "Daily Brief enabled" : "Daily Brief paused"
                );
              }}
            />
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="space-y-1.5 text-xs">
                <span className="font-medium text-fg-secondary">
                  Send time
                </span>
                <select
                  value={digestHour}
                  onChange={(e) => setDigestHour(Number(e.target.value))}
                  className="precision-input h-9 w-full rounded-lg px-2.5 text-xs cursor-pointer"
                >
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {formatHour(h)}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1.5 text-xs">
                <span className="font-medium text-fg-secondary">Timezone</span>
                <select
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="precision-input h-9 w-full rounded-lg px-2.5 text-xs cursor-pointer"
                >
                  {timezoneOptions.map((tz) => (
                    <option key={tz} value={tz}>
                      {tz.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="flex justify-end">
              <Button
                variant="secondary"
                size="sm"
                loading={savingKey === "digest"}
                onClick={() =>
                  void handleQuickSave(
                    "digest",
                    { digest_hour: digestHour, user_timezone: timezone },
                    "Daily Brief schedule saved"
                  )
                }
              >
                Save schedule
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle className="flex items-center gap-2">
                <Moon className="h-4 w-4 text-[#818CF8]" />
                Quiet Hours
              </CardTitle>
              <CardDescription>
                Hold regular alerts while you rest. Super Important senders can
                still reach you right away.
              </CardDescription>
            </div>
            <Switch
              checked={quietEnabled}
              onChange={(next) => {
                setQuietEnabled(next);
                void handleQuickSave(
                  "quiet_enabled",
                  { quiet_hours_enabled: next },
                  next ? "Quiet Hours turned on" : "Quiet Hours turned off"
                );
              }}
            />
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <label className="space-y-1.5 text-xs">
                <span className="font-medium text-fg-secondary">Start</span>
                <select
                  value={quietStart}
                  onChange={(e) => setQuietStart(Number(e.target.value))}
                  className="precision-input h-9 w-full rounded-lg px-2.5 text-xs cursor-pointer"
                >
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {formatHour(h)}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1.5 text-xs">
                <span className="font-medium text-fg-secondary">End</span>
                <select
                  value={quietEnd}
                  onChange={(e) => setQuietEnd(Number(e.target.value))}
                  className="precision-input h-9 w-full rounded-lg px-2.5 text-xs cursor-pointer"
                >
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {formatHour(h)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="flex justify-end">
              <Button
                variant="secondary"
                size="sm"
                loading={savingKey === "quiet"}
                onClick={() =>
                  void handleQuickSave(
                    "quiet",
                    {
                      quiet_start_hour: quietStart,
                      quiet_end_hour: quietEnd,
                    },
                    "Quiet Hours saved"
                  )
                }
              >
                Save hours
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Connected Accounts */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Connected accounts</CardTitle>
            <CardDescription>
              Signed in as <span className="font-medium text-fg">{user.email}</span>
            </CardDescription>
          </div>
          <Button
            variant="secondary"
            size="sm"
            loading={signingOut}
            onClick={() => void onSignOut()}
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </Button>
        </CardHeader>

        <div className="divide-y divide-border-hairline">
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
            <div className="flex items-center gap-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-border-hairline bg-canvas text-fg-secondary">
                <Mail className="h-4 w-4" />
              </span>
              <div>
                <div className="text-sm font-medium text-fg">Google / Gmail</div>
                <div className="text-xs text-fg-muted">
                  Only labels emails — never deletes messages
                </div>
              </div>
            </div>
            {user.gmail_connected ? (
              <Badge variant="healthy">
                <Check className="h-3 w-3" />
                Connected
              </Badge>
            ) : (
              <Button variant="primary" size="sm" onClick={handleConnectGoogle}>
                Connect Google
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
            <div className="flex items-center gap-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-border-hairline bg-canvas text-fg-secondary">
                <SlidersHorizontal className="h-4 w-4" />
              </span>
              <div>
                <div className="text-sm font-medium text-fg">Priorities</div>
                <div className="text-xs text-fg-muted">
                  Categories, keywords, and important senders
                </div>
              </div>
            </div>
            <Button variant="secondary" size="sm" onClick={onOpenPriorities}>
              Edit Priorities
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
            <div className="flex items-center gap-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-border-hairline bg-canvas text-fg-secondary">
                <Bot className="h-4 w-4" />
              </span>
              <div>
                <div className="text-sm font-medium text-fg">
                  Telegram Alerts
                </div>
                <div className="text-xs text-fg-muted">
                  Instant alerts for Important mail and your Daily Brief
                </div>
              </div>
            </div>
            {user.telegram_connected ? (
              <div className="flex items-center gap-2">
                <Badge variant="healthy">
                  <Check className="h-3 w-3" />
                  Connected
                </Badge>
                <Button
                  variant="ghost"
                  size="sm"
                  loading={linkingTg}
                  onClick={() => void handleLinkTelegram()}
                >
                  Open Bot
                  <ExternalLink className="h-3.5 w-3.5" />
                </Button>
              </div>
            ) : (
              <Button
                variant="primary"
                size="sm"
                loading={linkingTg}
                onClick={() => void handleLinkTelegram()}
              >
                Link Telegram
                <ExternalLink className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}
