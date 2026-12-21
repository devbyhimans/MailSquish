"use client";

import React, { useCallback, useEffect, useState } from "react";
import { motion } from "motion/react";
import {
  ArrowRight,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  RefreshCw,
  Settings2,
  ShieldCheck,
  SlidersHorizontal,
  Terminal,
} from "lucide-react";
import { OverviewView } from "@/components/views/OverviewView";
import { DigestWizardView } from "@/components/views/DigestWizardView";
import { SimulatorView } from "@/components/views/SimulatorView";
import { BrainRulesView } from "@/components/views/BrainRulesView";
import { SetupAccountView } from "@/components/views/SetupAccountView";
import {
  Badge,
  Button,
  Card,
  Drawer,
  EmailInspectorDrawer,
  LogoMark,
  Skeleton,
  Switch,
  ThemeToggle,
  ToastProvider,
  useToast,
} from "@/components/ui";
import { api, ApiError, authApi } from "@/lib/api";
import type {
  AuthUser,
  OverviewStats,
  ProcessedEmail,
  RuleAction,
  RulePatternType,
  SenderRule,
  SimulatorPreset,
} from "@/lib/types";

type NavId = "overview" | "digest" | "simulator" | "brain" | "setup";

const EMPTY_OVERVIEW: OverviewStats = {
  total_processed: 0,
  stage1_count: 0,
  stage2_count: 0,
  stage1_hit_rate: 0,
  rescued_count: 0,
  filtered_count: 0,
  uncertain_count: 0,
  pending_jobs: 0,
  dlq_jobs: 0,
  providers: [
    {
      provider: "groq",
      model: "env:GROQ_MODEL",
      state: "CLOSED",
      consecutive_failures: 0,
      retry_after_seconds: 0,
      configured: false,
    },
    {
      provider: "gemini",
      model: "env:GEMINI_MODEL",
      state: "CLOSED",
      consecutive_failures: 0,
      retry_after_seconds: 0,
      configured: false,
    },
    {
      provider: "cloudflare",
      model: "env:CF_MODEL",
      state: "CLOSED",
      consecutive_failures: 0,
      retry_after_seconds: 0,
      configured: false,
    },
  ],
  recent_emails: [],
};

const NAV_META: Record<
  NavId,
  { label: string; subtitle: string; icon: React.ReactNode }
> = {
  overview: {
    label: "Overview",
    subtitle: "Live triage telemetry, router health, and recent pipeline activity.",
    icon: <LayoutDashboard className="h-4 w-4 shrink-0" />,
  },
  digest: {
    label: "Filtered Digest",
    subtitle: "Searchable audit log of AI/Filtered mail with one-click rescue.",
    icon: <Inbox className="h-4 w-4 shrink-0" />,
  },
  simulator: {
    label: "Simulator",
    subtitle: "Interactive workbench for testing sanitization, Stage 1/2 routing, and JSON output.",
    icon: <Terminal className="h-4 w-4 shrink-0" />,
  },
  brain: {
    label: "Interest Brain & Rules",
    subtitle: "Plain-English triage instructions and zero-cost Redis sender rules.",
    icon: <SlidersHorizontal className="h-4 w-4 shrink-0" />,
  },
  setup: {
    label: "Setup & Account",
    subtitle: "Connection status, Gmail watch expiry, and session controls.",
    icon: <Settings2 className="h-4 w-4 shrink-0" />,
  },
};

const NAV_ORDER: NavId[] = ["overview", "digest", "simulator", "brain", "setup"];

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
          <LogoMark className="h-7 w-7" />
          <span className="text-lg font-semibold tracking-[-0.02em] text-fg">
            MailSquish
          </span>
          <span className="rounded border border-border-hairline bg-elevated px-1.5 py-0.5 font-mono text-[10px] text-fg-muted">
            v2
          </span>
        </div>

        <Card padded className="space-y-5">
          <div className="space-y-1.5 text-center">
            <h1 className="text-lg font-semibold tracking-[-0.02em] text-fg">
              Sign in with Google
            </h1>
            <p className="text-xs text-fg-secondary">
              Connect Gmail once for push-driven AI triage and zero-cost rule filtering.
            </p>
          </div>

          <div className="space-y-2.5">
            <a
              href={authApi.googleLoginUrl()}
              className="inline-flex h-10 w-full items-center justify-center gap-2.5 rounded-lg bg-cta-bg px-4 text-sm font-medium text-cta-fg transition-all duration-150 hover:bg-cta-hover active:scale-[0.98]"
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
                <Terminal className="h-3.5 w-3.5" />
                Enter Local Demo
              </Button>
            ) : null}
          </div>

          <p className="border-t border-border-hairline pt-4 text-center text-[11px] leading-relaxed text-fg-muted">
            Private beta: if Google displays an unverified app notice, click{" "}
            <span className="font-medium text-fg-secondary">
              Advanced → Go to MailSquish
            </span>{" "}
            to grant inbox triage access. MailSquish never permanently deletes emails.
          </p>
        </Card>

        <div className="flex items-center justify-center gap-2 text-[11px] text-fg-muted">
          <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" />
          <span>Signed HttpOnly session cookies · AES-256-GCM token encryption</span>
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

  const [activeNav, setActiveNav] = useState<NavId>("overview");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [autoPoll, setAutoPoll] = useState(true);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [apiOnline, setApiOnline] = useState(true);
  const [storeLabel, setStoreLabel] = useState("Neon Postgres · Redis");
  const [overview, setOverview] = useState<OverviewStats>(EMPTY_OVERVIEW);
  const [rules, setRules] = useState<SenderRule[]>([]);
  const [interests, setInterests] = useState("");
  const [inspectedEmail, setInspectedEmail] = useState<ProcessedEmail | null>(
    null
  );

  const fetchDashboardData = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true);
    try {
      const [ov, rl, intr, me] = await Promise.all([
        api.getOverview(),
        api.listRules(),
        api.getInterests(),
        authApi.me(),
      ]);
      setOverview(ov);
      setRules(rl);
      setInterests(intr.interests_prompt);
      setUser(me);
      setApiOnline(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        return;
      }
      setApiOnline(false);
    } finally {
      setLoading(false);
      if (manual) setRefreshing(false);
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
        setStoreLabel(
          healthRes.value.store_type === "in_memory"
            ? "Demo Store (Local)"
            : healthRes.value.store_type === "neon_postgres_redis"
              ? "Neon Postgres · Redis"
              : "Neon Postgres"
        );
        setApiOnline(true);
      }
      if (meRes.status === "fulfilled") {
        setUser(meRes.value);
        setInterests(meRes.value.interests_prompt || "");
        await fetchDashboardData(false);
      } else {
        setUser(null);
        setLoading(false);
      }
    } catch {
      setUser(null);
      setApiOnline(false);
      setLoading(false);
    } finally {
      setAuthChecked(true);
    }
  }, [fetchDashboardData]);

  useEffect(() => {
    void bootstrapAuth();
  }, [bootstrapAuth]);

  useEffect(() => {
    if (!autoPoll || !user) return;
    const id = setInterval(() => void fetchDashboardData(false), 8000);
    return () => clearInterval(id);
  }, [autoPoll, user, fetchDashboardData]);

  const handleDemoLogin = async () => {
    setEnteringDemo(true);
    try {
      const res = await authApi.demoLogin();
      setUser(res.user);
      setInterests(res.user.interests_prompt || "");
      await fetchDashboardData(false);
      push({
        tone: "success",
        title: "Signed in to local demo",
        description: res.user.email,
      });
    } catch (err) {
      push({
        tone: "error",
        title: "Demo login failed",
        description: err instanceof Error ? err.message : "Request failed",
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

  const handleSimulate = async (payload: {
    preset?: SimulatorPreset;
    sender?: string;
    subject?: string;
    body_html?: string;
    headers?: Record<string, string>;
  }) => {
    const res = await api.simulateEmail(payload);
    await fetchDashboardData(false);
    if (res.result) {
      push({
        tone: "success",
        title: `Classified as ${res.result.bucket}`,
        description: `${res.result.stage_resolved.toUpperCase()} · ${res.result.latency_ms}ms`,
      });
    }
    return res;
  };

  const handleResetRouter = async () => {
    await api.resetRouter();
    await fetchDashboardData(false);
    push({
      tone: "success",
      title: "Circuit breakers reset",
      description: "All LLM providers returned to CLOSED state.",
    });
  };

  const handleSaveInterests = async (text: string) => {
    const updated = await api.updateInterests(text);
    setInterests(updated.interests_prompt);
  };

  const handleAddRule = async (payload: {
    pattern: string;
    pattern_type: RulePatternType;
    action: RuleAction;
  }) => {
    await api.addRule(payload);
    await fetchDashboardData(false);
  };

  const handleDeleteRule = async (rule: SenderRule) => {
    await api.deleteRule(rule.id);
    await fetchDashboardData(false);
  };

  const handleRescue = async (processedId: string) => {
    const res = await api.rescueEmail(processedId);
    await fetchDashboardData(false);
    push({
      tone: "success",
      title: "Rescued to VIP",
      description: res.rule?.pattern || "Added sender to VIP rules.",
    });
  };

  const handleMuteSender = async (senderEmail: string) => {
    await api.addRule({
      pattern: senderEmail,
      pattern_type: "email",
      action: "mute",
    });
    await fetchDashboardData(false);
    push({
      tone: "info",
      title: "Sender muted",
      description: senderEmail,
    });
  };

  const handleSelectNav = (id: NavId) => {
    setActiveNav(id);
    setMobileNavOpen(false);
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

  const activeMeta = NAV_META[activeNav];
  const statusTone = apiOnline ? "healthy" : "urgent";
  const statusLabel = apiOnline ? "Pipeline Active" : "API Offline";

  const renderSidebarContent = () => (
    <div className="flex h-full flex-col">
      {/* Brand Header */}
      <div className="flex h-14 items-center gap-2.5 border-b border-border-hairline px-4">
        <LogoMark className="h-6 w-6 shrink-0" />
        <span className="text-sm font-semibold tracking-[-0.02em] text-fg">
          MailSquish
        </span>
        <span className="ml-auto rounded border border-border-hairline bg-elevated px-1.5 py-0.5 font-mono text-[10px] text-fg-muted">
          v2
        </span>
      </div>

      {/* Primary Navigation */}
      <nav aria-label="Workspace navigation" className="flex-1 space-y-0.5 p-3">
        {NAV_ORDER.map((id) => {
          const item = NAV_META[id];
          const active = activeNav === id;
          const count =
            id === "digest"
              ? overview.filtered_count
              : id === "brain"
                ? rules.length
                : null;
          return (
            <button
              key={id}
              type="button"
              onClick={() => handleSelectNav(id)}
              className={`relative flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors duration-150 cursor-pointer ${
                active
                  ? "text-fg"
                  : "text-fg-secondary hover:bg-elevated/60 hover:text-fg"
              }`}
            >
              {active ? (
                <motion.span
                  layoutId="sidebar-active-bg"
                  transition={{ type: "spring", stiffness: 500, damping: 38 }}
                  className="absolute inset-0 rounded-lg border border-border-hairline bg-elevated"
                  aria-hidden="true"
                />
              ) : null}
              {active ? (
                <motion.span
                  layoutId="sidebar-active-bar"
                  transition={{ type: "spring", stiffness: 500, damping: 38 }}
                  className="absolute bottom-1.5 left-0 top-1.5 w-[2px] rounded-full bg-[#6366F1]"
                  aria-hidden="true"
                />
              ) : null}
              <span
                className={`relative z-10 ${
                  active ? "text-[#6366F1] dark:text-[#818CF8]" : "text-fg-muted"
                }`}
              >
                {item.icon}
              </span>
              <span className="relative z-10 flex-1 truncate text-left">
                {item.label}
              </span>
              {count !== null && count > 0 ? (
                <span className="relative z-10 font-mono text-[10px] text-fg-muted tabular-nums">
                  {count}
                </span>
              ) : null}
            </button>
          );
        })}
      </nav>

      {/* Sidebar Footer */}
      <div className="space-y-2.5 border-t border-border-hairline p-3">
        <div className="rounded-lg border border-border-hairline bg-canvas/60 px-2.5 py-2">
          <div className="flex items-center gap-1.5">
            <span className="relative flex h-1.5 w-1.5 shrink-0">
              {statusTone === "healthy" ? (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#10B981] opacity-60" />
              ) : null}
              <span
                className={`relative inline-flex h-1.5 w-1.5 rounded-full ${
                  statusTone === "healthy" ? "bg-[#10B981]" : "bg-[#F43F5E]"
                }`}
              />
            </span>
            <span className="truncate text-[11px] font-medium text-fg">
              {statusLabel}
            </span>
          </div>
          <p className="mt-0.5 truncate font-mono text-[10px] text-fg-muted">
            {storeLabel}
          </p>
        </div>

        <ThemeToggle />
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas text-fg">
      {/* Desktop Fixed Sidebar */}
      <aside className="sticky top-0 hidden h-screen border-r border-border-hairline bg-surface/95 md:flex md:w-60 md:shrink-0 md:flex-col">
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

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Sticky Topbar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-border-hairline bg-canvas/80 px-4 backdrop-blur-md md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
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
            <div className="mr-1 hidden items-center lg:flex">
              <Switch
                checked={autoPoll}
                onChange={setAutoPoll}
                label="Live Sync"
              />
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => handleSelectNav("simulator")}
              className="hidden sm:inline-flex"
            >
              <Terminal className="h-3.5 w-3.5" />
              Test Email
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Refresh telemetry"
              loading={refreshing}
              onClick={() => void fetchDashboardData(true)}
            >
              {refreshing ? null : <RefreshCw className="h-4 w-4" />}
            </Button>
            <button
              type="button"
              onClick={() => handleSelectNav("setup")}
              className="hidden cursor-pointer sm:inline-flex"
              title={user.email}
            >
              <Badge variant="neutral" dot pill className="max-w-[180px] truncate">
                <span className="truncate font-mono text-[10px]">
                  {user.email}
                </span>
              </Badge>
            </button>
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
        <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-6 md:px-6">
          <motion.div
            key={activeNav}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16, ease: "easeOut" }}
          >
            {activeNav === "overview" ? (
              <OverviewView
                stats={overview}
                loading={loading}
                onRefresh={() => fetchDashboardData(true)}
                onResetRouter={handleResetRouter}
                onOpenSimulator={() => handleSelectNav("simulator")}
                onInspectEmail={setInspectedEmail}
              />
            ) : null}

            {activeNav === "digest" ? (
              <DigestWizardView
                emails={overview.recent_emails}
                onRescue={handleRescue}
                onInspectEmail={setInspectedEmail}
                onOpenSimulator={() => handleSelectNav("simulator")}
              />
            ) : null}

            {activeNav === "simulator" ? (
              <SimulatorView onSimulate={handleSimulate} />
            ) : null}

            {activeNav === "brain" ? (
              <BrainRulesView
                interests={interests}
                rules={rules}
                onSaveInterests={handleSaveInterests}
                onAddRule={handleAddRule}
                onDeleteRule={handleDeleteRule}
              />
            ) : null}

            {activeNav === "setup" ? (
              <SetupAccountView
                user={user}
                hasInterests={Boolean(interests.trim())}
                signingOut={signingOut}
                onOpenBrain={() => handleSelectNav("brain")}
                onOpenSimulator={() => handleSelectNav("simulator")}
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
        onRescue={handleRescue}
        onMuteSender={handleMuteSender}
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
