"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import {
  Archive,
  ArrowRight,
  ChevronDown,
  Home,
  LogOut,
  Menu,
  PauseCircle,
  PlayCircle,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { HomeView } from "@/components/views/HomeView";
import { CleanedView } from "@/components/views/CleanedView";
import { PrioritiesView } from "@/components/views/PrioritiesView";
import { SettingsView } from "@/components/views/SettingsView";
import {
  Button,
  Card,
  Drawer,
  EmailInspectorDrawer,
  LogoMark,
  Skeleton,
  ThemeToggle,
  ToastProvider,
  useToast,
} from "@/components/ui";
import { api, ApiError, authApi } from "@/lib/api";
import type {
  AuthUser,
  OverviewStats,
  PauseMode,
  ProcessedEmail,
  RuleAction,
  RulePatternType,
  SenderRule,
  UserSettingsUpdate,
} from "@/lib/types";

type NavId = "home" | "cleaned" | "priorities" | "settings";

const EMPTY_OVERVIEW: OverviewStats = {
  total_processed: 0,
  rescued_count: 0,
  filtered_count: 0,
  uncertain_count: 0,
  recent_emails: [],
};

const NAV_META: Record<
  NavId,
  { label: string; subtitle: string; icon: React.ReactNode }
> = {
  home: {
    label: "Home",
    subtitle: "A calm summary of your recent mail.",
    icon: <Home className="h-4 w-4 shrink-0" />,
  },
  cleaned: {
    label: "Cleaned",
    subtitle: "Low-priority mail kept safely under MailSquish/Cleaned.",
    icon: <Archive className="h-4 w-4 shrink-0" />,
  },
  priorities: {
    label: "Priorities",
    subtitle: "Decide what reaches you right away and what waits quietly.",
    icon: <SlidersHorizontal className="h-4 w-4 shrink-0" />,
  },
  settings: {
    label: "Settings",
    subtitle: "Safe Mode, Daily Brief, Quiet Hours, and connected accounts.",
    icon: <Settings className="h-4 w-4 shrink-0" />,
  },
};

const NAV_ORDER: NavId[] = ["home", "cleaned", "priorities", "settings"];

function isUserPaused(user: AuthUser | null): boolean {
  if (!user) return false;
  if (!user.is_active) return true;
  if (!user.paused_until) return false;
  return new Date(user.paused_until).getTime() > Date.now();
}

function SignInScreen({
  demoMode,
  onDemoLogin,
  enteringDemo,
}: {
  demoMode: boolean;
  onDemoLogin: () => Promise<void>;
  enteringDemo: boolean;
}) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas px-4 py-12">
      <div className="absolute right-4 top-4">
        <ThemeToggle compact />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, ease: "easeOut" }}
        className="w-full max-w-md space-y-5"
      >
        <div className="flex items-center justify-center gap-2.5">
          <LogoMark className="h-8 w-8" />
          <span className="text-lg font-semibold tracking-[-0.02em] text-fg">
            MailSquish
          </span>
        </div>

        <Card padded className="space-y-5">
          <div className="space-y-1.5 text-center">
            <h1 className="text-lg font-semibold tracking-[-0.02em] text-fg">
              A calmer Gmail inbox
            </h1>
            <p className="text-xs leading-relaxed text-fg-secondary">
              Important emails stay front and center, routine updates wait for
              your Daily Brief, and clutter stays neatly labeled.
            </p>
          </div>

          <div className="space-y-2.5">
            <a
              href={authApi.googleLoginUrl()}
              className="inline-flex h-10 w-full items-center justify-center gap-2.5 rounded-lg border border-[#5147F5]/60 bg-gradient-to-b from-[#6C65FF] to-[#5B52F5] px-4 text-sm font-medium text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.22),0_6px_18px_-4px_rgba(99,91,255,0.45)] transition-all duration-150 hover:from-[#5F58F7] hover:to-[#4D44E8] active:scale-[0.98]"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                className="h-4 w-4 shrink-0"
              >
                <path
                  fill="currentColor"
                  d="M21.8 12.23c0-.7-.06-1.37-.18-2.02H12v3.83h5.5a4.7 4.7 0 0 1-2.04 3.09v2.56h3.3c1.93-1.78 3.04-4.4 3.04-7.46Z"
                />
                <path
                  fill="currentColor"
                  d="M12 22c2.75 0 5.06-.91 6.75-2.46l-3.3-2.56c-.91.61-2.08.98-3.45.98-2.65 0-4.9-1.79-5.7-4.2H2.89v2.64A10 10 0 0 0 12 22Z"
                />
                <path
                  fill="currentColor"
                  d="M6.3 13.76A5.97 5.97 0 0 1 5.98 12c0-.61.11-1.21.32-1.76V7.6H2.89A10 10 0 0 0 2 12c0 1.61.39 3.14 1.07 4.4l3.23-2.64Z"
                />
                <path
                  fill="currentColor"
                  d="M12 6.04c1.5 0 2.84.51 3.9 1.52l2.92-2.92C17.05 2.99 14.74 2 12 2a10 10 0 0 0-9.11 5.6l3.41 2.64c.8-2.41 3.05-4.2 5.7-4.2Z"
                />
              </svg>
              <span>Continue with Google</span>
              <ArrowRight className="h-3.5 w-3.5 opacity-70" />
            </a>

            {demoMode ? (
              <Button
                variant="secondary"
                size="lg"
                className="w-full"
                loading={enteringDemo}
                onClick={() => void onDemoLogin()}
              >
                Try interactive demo
              </Button>
            ) : null}
          </div>

          <p className="border-t border-border-hairline pt-4 text-center text-[11px] leading-relaxed text-fg-muted">
            Private beta: if Google shows an unverified app screen, click{" "}
            <span className="font-medium text-fg-secondary">
              Advanced → Go to MailSquish
            </span>
            . MailSquish never deletes your emails.
          </p>
        </Card>

        <div className="flex items-center justify-center gap-2 text-[11px] text-fg-muted">
          <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
          <span>Safe label-only organization · Never deletes anything</span>
        </div>
      </motion.div>
    </div>
  );
}

function WorkspaceShell() {
  const { push } = useToast();
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [demoMode, setDemoMode] = useState(false);
  const [enteringDemo, setEnteringDemo] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const [activeNav, setActiveNav] = useState<NavId>("home");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [pauseMenuOpen, setPauseMenuOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState<OverviewStats>(EMPTY_OVERVIEW);
  const [rules, setRules] = useState<SenderRule[]>([]);
  const [inspectedEmail, setInspectedEmail] = useState<ProcessedEmail | null>(
    null
  );

  const lastFetchRef = useRef<number>(0);
  const tzSyncedRef = useRef<boolean>(false);

  const fetchDashboardData = useCallback(async () => {
    lastFetchRef.current = Date.now();
    try {
      const [ov, rl, me] = await Promise.all([
        api.getOverview(),
        api.listRules(),
        authApi.me(),
      ]);
      setOverview(ov);
      setRules(rl);
      setUser(me);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const bootstrapAuth = useCallback(async () => {
    try {
      const [healthRes, meRes] = await Promise.allSettled([
        authApi.health(),
        authApi.me(),
      ]);
      if (healthRes.status === "fulfilled") {
        setDemoMode(healthRes.value.demo_mode);
      }
      if (meRes.status === "fulfilled") {
        setUser(meRes.value);
        await fetchDashboardData();
      } else {
        setUser(null);
        setLoading(false);
      }
    } catch {
      setUser(null);
      setLoading(false);
    } finally {
      setAuthChecked(true);
    }
  }, [fetchDashboardData]);

  useEffect(() => {
    void bootstrapAuth();
  }, [bootstrapAuth]);

  // Auto-detect browser timezone once per session on initial load
  useEffect(() => {
    if (!user || tzSyncedRef.current) return;
    tzSyncedRef.current = true;
    try {
      const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (
        browserTz &&
        browserTz !== user.user_timezone &&
        !sessionStorage.getItem("mailsquish-tz-synced")
      ) {
        sessionStorage.setItem("mailsquish-tz-synced", "1");
        void api
          .updateSettings({ user_timezone: browserTz })
          .then((updated) => setUser(updated))
          .catch(() => {
            /* ignore optional timezone detection errors */
          });
      }
    } catch {
      /* ignore Intl errors */
    }
  }, [user]);

  // Silent focus/visibilitychange refresh (throttled to 30s)
  useEffect(() => {
    if (!user) return;
    const handleFocus = () => {
      if (document.visibilityState === "hidden") return;
      if (Date.now() - lastFetchRef.current >= 30_000) {
        void fetchDashboardData();
      }
    };
    window.addEventListener("focus", handleFocus);
    document.addEventListener("visibilitychange", handleFocus);
    return () => {
      window.removeEventListener("focus", handleFocus);
      document.removeEventListener("visibilitychange", handleFocus);
    };
  }, [user, fetchDashboardData]);

  const handleDemoLogin = async () => {
    setEnteringDemo(true);
    try {
      const res = await authApi.demoLogin();
      setUser(res.user);
      await fetchDashboardData();
      push({ tone: "success", title: "Welcome to MailSquish" });
    } catch (err) {
      push({
        tone: "error",
        title: "Could not start demo",
        description: err instanceof Error ? err.message : "Please try again.",
      });
    } finally {
      setEnteringDemo(false);
    }
  };

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      await authApi.logout();
      setUser(null);
      setOverview(EMPTY_OVERVIEW);
      setRules([]);
      setInspectedEmail(null);
      push({ tone: "info", title: "Signed out" });
    } finally {
      setSigningOut(false);
    }
  };

  const handleSaveSettings = async (payload: UserSettingsUpdate) => {
    const updated = await api.updateSettings(payload);
    setUser(updated);
  };

  const handlePause = async (mode: PauseMode) => {
    setPauseMenuOpen(false);
    const updated = await api.pause(mode);
    setUser(updated);
    push({
      tone: mode === "resume" ? "success" : "info",
      title:
        mode === "resume"
          ? "Protection resumed"
          : mode === "1h"
            ? "Paused for 1 hour"
            : mode === "tomorrow"
              ? "Paused until tomorrow morning"
              : "Paused until you resume",
    });
  };

  const handleAddRule = async (payload: {
    pattern: string;
    pattern_type: RulePatternType;
    action: RuleAction;
    label?: string | null;
  }) => {
    await api.addRule(payload);
    await fetchDashboardData();
  };

  const handleDeleteRule = async (rule: SenderRule) => {
    await api.deleteRule(rule.id);
    await fetchDashboardData();
  };

  const handleMoveEmail = async (
    email: ProcessedEmail,
    destination: "inbox" | "cleaned"
  ) => {
    const previousDest: "inbox" | "cleaned" =
      destination === "inbox" ? "cleaned" : "inbox";
    await api.moveEmail(email.id, destination);
    await fetchDashboardData();
    push({
      tone: "success",
      title:
        destination === "inbox" ? "Moved to Inbox" : "Moved to Cleaned",
      description: email.subject,
      actionLabel: "Undo",
      onAction: async () => {
        await api.moveEmail(email.id, previousDest);
        await fetchDashboardData();
      },
    });
  };

  const handleSetSenderPriority = async (
    senderEmail: string,
    action: RuleAction,
    senderName: string
  ) => {
    const prevRule = rules.find((r) => r.pattern === senderEmail);
    const added = await api.addRule({
      pattern: senderEmail,
      pattern_type: "email",
      action,
      label: senderName !== senderEmail ? senderName : null,
    });
    await fetchDashboardData();
    const labelMap: Record<RuleAction, string> = {
      super_important: "Super Important",
      keep_inbox: "Keep in Inbox",
      daily_summary: "Daily Summary",
      always_skip: "Always Skip",
    };
    push({
      tone: "success",
      title: `Set to ${labelMap[action]}`,
      description: senderEmail,
      actionLabel: "Undo",
      onAction: async () => {
        if (prevRule) {
          await api.addRule({
            pattern: prevRule.pattern,
            pattern_type: prevRule.pattern_type,
            action: prevRule.action,
            label: prevRule.label,
          });
        } else {
          await api.deleteRule(added.id);
        }
        await fetchDashboardData();
      },
    });
  };

  const handleSelectNav = (id: NavId) => {
    setActiveNav(id);
    setMobileNavOpen(false);
    setPauseMenuOpen(false);
  };

  if (!authChecked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
        <div className="w-full max-w-sm space-y-3">
          <div className="flex items-center justify-center gap-2.5 pb-2">
            <LogoMark className="h-6 w-6" />
            <span className="text-sm font-semibold text-fg">MailSquish</span>
          </div>
          <Skeleton className="h-24 w-full rounded-xl" />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <SignInScreen
        demoMode={demoMode}
        onDemoLogin={handleDemoLogin}
        enteringDemo={enteringDemo}
      />
    );
  }

  const paused = isUserPaused(user);
  const activeMeta = NAV_META[activeNav];
  const statusLabel = paused
    ? "Paused"
    : user.safe_mode
      ? "Safe Mode"
      : "Protecting your inbox";
  const statusDotColor = paused ? "bg-[#F59E0B]" : "bg-[#10B981]";

  const renderSidebarContent = () => (
    <div className="flex h-full flex-col">
      {/* Brand Header */}
      <div className="flex h-14 items-center gap-2.5 border-b border-border-hairline px-4">
        <LogoMark className="h-6 w-6 shrink-0" />
        <span className="text-sm font-semibold tracking-[-0.02em] text-fg">
          MailSquish
        </span>
      </div>

      {/* 4-Tab Navigation */}
      <nav aria-label="Main navigation" className="flex-1 space-y-0.5 p-3">
        {NAV_ORDER.map((id) => {
          const item = NAV_META[id];
          const active = activeNav === id;
          const count =
            id === "cleaned"
              ? overview.filtered_count
              : id === "priorities"
                ? rules.length
                : null;
          return (
            <button
              key={id}
              type="button"
              onClick={() => handleSelectNav(id)}
              className={`relative flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium transition-colors duration-150 cursor-pointer ${
                active
                  ? "text-white"
                  : "text-fg-secondary hover:bg-[#635BFF]/[0.06] hover:text-fg dark:hover:bg-elevated/70"
              }`}
            >
              {active ? (
                <motion.span
                  layoutId="sidebar-active-bg"
                  transition={{ type: "spring", stiffness: 500, damping: 38 }}
                  className="absolute inset-0 rounded-xl bg-gradient-to-r from-[#635BFF] to-[#7A72FF] shadow-[0_6px_16px_-6px_rgba(99,91,255,0.55)]"
                  aria-hidden="true"
                />
              ) : null}
              <span
                className={`relative z-10 ${
                  active ? "text-white" : "text-fg-muted"
                }`}
              >
                {item.icon}
              </span>
              <span className="relative z-10 flex-1 truncate text-left">
                {item.label}
              </span>
              {count !== null && count > 0 ? (
                <span
                  className={`relative z-10 text-[10px] tabular-nums ${
                    active ? "text-white/90" : "text-fg-muted"
                  }`}
                >
                  {count}
                </span>
              ) : active ? (
                <span
                  className="relative z-10 h-1.5 w-1.5 rounded-full bg-white/85"
                  aria-hidden="true"
                />
              ) : null}
            </button>
          );
        })}
      </nav>

      {/* Sidebar Footer */}
      <div className="space-y-2.5 border-t border-border-hairline p-3">
        <div className="rounded-lg border border-border-hairline bg-canvas/60 px-2.5 py-2">
          <div className="flex items-center gap-2">
            <span className="relative flex h-1.5 w-1.5 shrink-0">
              {!paused ? (
                <span
                  className={`absolute inline-flex h-full w-full animate-ping rounded-full ${statusDotColor} opacity-55`}
                />
              ) : null}
              <span
                className={`relative inline-flex h-1.5 w-1.5 rounded-full ${statusDotColor}`}
              />
            </span>
            <span className="truncate text-[11px] font-medium text-fg">
              {statusLabel}
            </span>
          </div>
          <p className="mt-0.5 truncate text-[10px] text-fg-muted">
            {user.email}
          </p>
        </div>

        <ThemeToggle />
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-canvas text-fg">
      {/* Desktop Fixed Full-Height Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 border-r border-border-hairline bg-sidebar md:flex md:flex-col">
        {renderSidebarContent()}
      </aside>

      {/* Mobile Slide-Over Sidebar */}
      <Drawer
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        side="left"
        widthClass="max-w-[260px]"
      >
        <div className="-mx-5 -my-4 h-full">{renderSidebarContent()}</div>
      </Drawer>

      {/* Main Content */}
      <div className="flex min-h-screen min-w-0 flex-1 flex-col md:pl-60">
        {/* Sticky Topbar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-border-hairline bg-canvas/80 px-4 backdrop-blur-md md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open menu"
              className="inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-border-hairline bg-surface text-fg-secondary hover:text-fg md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-semibold tracking-[-0.01em] text-fg">
                {activeMeta.label}
              </h1>
              <p className="hidden truncate text-[11px] text-fg-muted sm:block">
                {activeMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Pause / Resume Popover */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setPauseMenuOpen((prev) => !prev)}
                className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-border-hairline bg-surface px-2.5 text-xs font-medium text-fg transition-colors hover:border-border-hover hover:bg-elevated"
              >
                {paused ? (
                  <PauseCircle className="h-3.5 w-3.5 text-[#F59E0B]" />
                ) : (
                  <PlayCircle className="h-3.5 w-3.5 text-[#10B981]" />
                )}
                <span className="hidden sm:inline">{statusLabel}</span>
                <ChevronDown className="h-3.5 w-3.5 text-fg-muted" />
              </button>

              {pauseMenuOpen ? (
                <>
                  <div
                    className="fixed inset-0 z-40"
                    onClick={() => setPauseMenuOpen(false)}
                  />
                  <div className="absolute right-0 top-10 z-50 w-52 rounded-xl border border-border-hairline bg-surface p-1.5 shadow-lg">
                    {paused ? (
                      <button
                        type="button"
                        onClick={() => void handlePause("resume")}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-[#10B981] hover:bg-elevated cursor-pointer"
                      >
                        <PlayCircle className="h-3.5 w-3.5" />
                        Resume protection
                      </button>
                    ) : (
                      <>
                        <div className="px-2.5 py-1.5 text-[11px] text-fg-muted">
                          Pause sorting &amp; alerts
                        </div>
                        <button
                          type="button"
                          onClick={() => void handlePause("1h")}
                          className="flex w-full items-center rounded-lg px-2.5 py-2 text-xs text-fg hover:bg-elevated cursor-pointer"
                        >
                          For 1 hour
                        </button>
                        <button
                          type="button"
                          onClick={() => void handlePause("tomorrow")}
                          className="flex w-full items-center rounded-lg px-2.5 py-2 text-xs text-fg hover:bg-elevated cursor-pointer"
                        >
                          Until tomorrow (8 AM)
                        </button>
                        <button
                          type="button"
                          onClick={() => void handlePause("indefinite")}
                          className="flex w-full items-center rounded-lg px-2.5 py-2 text-xs text-fg hover:bg-elevated cursor-pointer"
                        >
                          Until I resume
                        </button>
                      </>
                    )}
                  </div>
                </>
              ) : null}
            </div>

            <Button
              variant="ghost"
              size="icon"
              aria-label="Sign out"
              title="Sign out"
              loading={signingOut}
              onClick={() => void handleSignOut()}
            >
              {signingOut ? null : <LogOut className="h-4 w-4" />}
            </Button>
          </div>
        </header>

        {/* Active View */}
        <main className="mx-auto w-full max-w-[1160px] flex-1 px-4 py-6 md:px-6">
          <motion.div
            key={activeNav}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16, ease: "easeOut" }}
          >
            {activeNav === "home" ? (
              <HomeView
                user={user}
                emails={overview.recent_emails}
                loading={loading}
                onInspectEmail={setInspectedEmail}
                onOpenSettings={() => handleSelectNav("settings")}
                onPreviewRecent={() => api.previewRecent()}
              />
            ) : null}

            {activeNav === "cleaned" ? (
              <CleanedView
                emails={overview.recent_emails}
                onMoveEmail={handleMoveEmail}
                onInspectEmail={setInspectedEmail}
              />
            ) : null}

            {activeNav === "priorities" ? (
              <PrioritiesView
                user={user}
                rules={rules}
                onSaveSettings={handleSaveSettings}
                onAddRule={handleAddRule}
                onDeleteRule={handleDeleteRule}
              />
            ) : null}

            {activeNav === "settings" ? (
              <SettingsView
                user={user}
                isPaused={paused}
                signingOut={signingOut}
                onSaveSettings={handleSaveSettings}
                onPause={handlePause}
                onOpenPriorities={() => handleSelectNav("priorities")}
                onSignOut={handleSignOut}
              />
            ) : null}
          </motion.div>
        </main>
      </div>

      {/* Shared Email Inspector Drawer */}
      <EmailInspectorDrawer
        email={inspectedEmail}
        onClose={() => setInspectedEmail(null)}
        onMoveEmail={handleMoveEmail}
        onSetSenderPriority={handleSetSenderPriority}
      />
    </div>
  );
}

export default function HomePage() {
  return (
    <ToastProvider>
      <WorkspaceShell />
    </ToastProvider>
  );
}
