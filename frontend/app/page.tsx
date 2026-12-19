"use client";

import React, { useCallback, useEffect, useState } from "react";
import { motion } from "motion/react";
import {
  Brain,
  FlaskConical,
  LayoutDashboard,
  ShieldCheck,
  Sparkles,
  UserCircle2,
} from "lucide-react";
import { OverviewView } from "@/components/views/OverviewView";
import { SimulatorView } from "@/components/views/SimulatorView";
import { BrainRulesView } from "@/components/views/BrainRulesView";
import { DigestWizardView } from "@/components/views/DigestWizardView";
import { AuthPanel } from "@/components/views/AuthPanel";
import { JellyToggle, SquishBadge } from "@/components/jelly";
import { api } from "@/lib/api";
import { authClient } from "@/lib/auth/client";
import type {
  OverviewStats,
  RuleAction,
  RulePatternType,
  SenderRule,
  SimulatorPreset,
} from "@/lib/types";

type TabId = "overview" | "simulator" | "brain" | "digest" | "account";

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
    { provider: "groq", model: "env:GROQ_MODEL", state: "CLOSED", consecutive_failures: 0, retry_after_seconds: 0, configured: false },
    { provider: "gemini", model: "env:GEMINI_MODEL", state: "CLOSED", consecutive_failures: 0, retry_after_seconds: 0, configured: false },
    { provider: "cloudflare", model: "env:CF_MODEL", state: "CLOSED", consecutive_failures: 0, retry_after_seconds: 0, configured: false },
  ],
  recent_emails: [],
};

const TABS: { id: TabId; label: string; icon: React.ReactNode }[] = [
  { id: "overview", label: "Live Overview", icon: <LayoutDashboard className="h-4 w-4" /> },
  { id: "simulator", label: "Email Simulator", icon: <FlaskConical className="h-4 w-4" /> },
  { id: "brain", label: "Interest Brain", icon: <Brain className="h-4 w-4" /> },
  { id: "digest", label: "Digest & Setup", icon: <ShieldCheck className="h-4 w-4" /> },
  { id: "account", label: "Account", icon: <UserCircle2 className="h-4 w-4" /> },
];

export default function HomePage() {
  const [tab, setTab] = useState<TabId>("overview");
  const [autoPoll, setAutoPoll] = useState(true);
  const [apiOnline, setApiOnline] = useState(true);
  const [isSignedIn, setIsSignedIn] = useState<boolean | null>(null);
  const [overview, setOverview] = useState<OverviewStats>(EMPTY_OVERVIEW);
  const [rules, setRules] = useState<SenderRule[]>([]);
  const [interests, setInterests] = useState(
    "Job interviews, engineering opportunities, bank alerts, OTPs, flight tickets, and urgent personal messages."
  );

  const loadAll = useCallback(async () => {
    try {
      const session = await authClient.getSession();
      const signedIn = Boolean(session?.data?.user);
      setIsSignedIn(signedIn);
      if (!signedIn) {
        return;
      }
      const [ov, rl, intr] = await Promise.all([
        api.getOverview(),
        api.listRules(),
        api.getInterests(),
      ]);
      setOverview(ov);
      setRules(rl);
      setInterests(intr.interests_prompt);
      setApiOnline(true);
    } catch {
      setApiOnline(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!autoPoll) return;
    const id = setInterval(loadAll, 8000);
    return () => clearInterval(id);
  }, [autoPoll, loadAll]);

  const handleSimulate = async (payload: {
    preset?: SimulatorPreset;
    sender?: string;
    subject?: string;
    body_html?: string;
  }) => {
    const res = await api.simulateEmail(payload);
    await loadAll();
    return res;
  };

  const handleResetRouter = async () => {
    await api.resetRouter();
    await loadAll();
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
    await loadAll();
  };

  const handleDeleteRule = async (rule: SenderRule) => {
    await api.deleteRule(rule.id);
    await loadAll();
  };

  const handleRescue = async (processedId: string) => {
    await api.rescueEmail(processedId);
    await loadAll();
  };

  const filteredEmails = overview.recent_emails.filter(
    (e) => e.bucket === "useless"
  );

  return (
    <main className="mx-auto max-w-6xl px-4 py-6 md:px-8 md:py-8 space-y-6">
      {/* Header */}
      <header className="jelly-card rounded-4xl p-5 md:p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <motion.div
            whileHover={{ rotate: [0, -8, 8, -4, 0], scale: 1.08 }}
            transition={{ duration: 0.45 }}
            className="flex h-12 w-12 items-center justify-center rounded-3xl bg-gradient-to-br from-coral via-mango to-blueberry text-white shadow-lg"
          >
            <Sparkles className="h-6 w-6" />
          </motion.div>
          <div>
            <h1 className="font-display text-2xl md:text-3xl font-bold tracking-tight text-plum">
              MailSquish
            </h1>
            <p className="text-xs md:text-sm font-bold text-plum/60">
              Push-driven AI Gmail triage · Safe label-only archiving
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <SquishBadge
            tone={isSignedIn === false ? "mango" : apiOnline ? "mint" : "coral"}
            pulse
          >
            {isSignedIn === false
              ? "SIGN IN REQUIRED"
              : apiOnline
                ? "API CONNECTED"
                : "API OFFLINE"}
          </SquishBadge>
          <JellyToggle
            checked={autoPoll}
            onChange={setAutoPoll}
            label="Live Sync"
            activeColor="mint"
          />
        </div>
      </header>

      {/* Tactile Jelly Tab Navigation */}
      <nav
        aria-label="Dashboard views"
        className="flex flex-wrap items-center gap-2.5"
      >
        {TABS.map((t) => {
          const active = tab === t.id;
          return (
            <motion.button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              whileHover={{ scaleX: 1.04, scaleY: 0.96 }}
              whileTap={{ scaleX: 1.07, scaleY: 0.9, y: 2 }}
              transition={{ type: "spring", stiffness: 420, damping: 14, mass: 0.8 }}
              className={`relative inline-flex items-center gap-2 rounded-3xl px-4 py-2.5 text-sm font-display font-bold cursor-pointer border-b-4 transition-colors ${
                active
                  ? "bg-gradient-to-b from-[#8A83FF] to-[#5B52F5] border-b-[#3F36CC] text-white shadow-[0_8px_18px_-6px_rgba(108,99,255,0.5)]"
                  : "bg-white/85 border-b-[#DED7F2] text-plum/80 hover:bg-white"
              }`}
            >
              {t.icon}
              {t.label}
            </motion.button>
          );
        })}
      </nav>

      {/* Active View */}
      <section>
        {tab === "overview" ? (
          <OverviewView
            stats={overview}
            onRefresh={loadAll}
            onResetRouter={handleResetRouter}
            onOpenSimulator={() => setTab("simulator")}
          />
        ) : null}
        {tab === "simulator" ? (
          <SimulatorView onSimulate={handleSimulate} />
        ) : null}
        {tab === "brain" ? (
          <BrainRulesView
            interests={interests}
            rules={rules}
            onSaveInterests={handleSaveInterests}
            onAddRule={handleAddRule}
            onDeleteRule={handleDeleteRule}
          />
        ) : null}
        {tab === "digest" ? (
          <DigestWizardView
            filteredEmails={filteredEmails}
            onRescue={handleRescue}
          />
        ) : null}
        {tab === "account" ? <AuthPanel /> : null}
      </section>
    </main>
  );
}
