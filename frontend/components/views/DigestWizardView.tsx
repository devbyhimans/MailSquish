"use client";

import React from "react";
import { motion } from "motion/react";
import {
  Bot,
  Brain,
  CheckCircle2,
  LifeBuoy,
  MailCheck,
  ShieldCheck,
} from "lucide-react";
import { BouncyCard, JellyButton, SquishBadge } from "../jelly";
import type { ProcessedEmail } from "@/lib/types";

interface DigestWizardViewProps {
  filteredEmails: ProcessedEmail[];
  onRescue: (processedId: string) => Promise<void>;
}

const SETUP_STEPS = [
  {
    step: 1,
    title: "Connect Google OAuth",
    desc: "Set OAuth Consent Screen to In Production (unverified, <100 users) to prevent 7-day refresh-token expiry. Tokens are AES-256-GCM encrypted.",
    tone: "coral" as const,
    icon: <MailCheck className="h-5 w-5" />,
  },
  {
    step: 2,
    title: "Set Your Interests",
    desc: "Describe what matters in plain English inside Interest Brain. MailSquish pairs Stage 1 sender rules with Stage 2 LLM triage.",
    tone: "blueberry" as const,
    icon: <Brain className="h-5 w-5" />,
  },
  {
    step: 3,
    title: "Link Telegram Bot",
    desc: "Wire /webhooks/telegram for instant urgent alerts with Always VIP, Mute Sender, and Wrong Bucket feedback buttons.",
    tone: "mint" as const,
    icon: <Bot className="h-5 w-5" />,
  },
];

export function DigestWizardView({
  filteredEmails,
  onRescue,
}: DigestWizardViewProps) {
  return (
    <div className="space-y-6">
      {/* 3-Step Animated Setup Wizard */}
      <BouncyCard>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <h2 className="font-display text-xl font-bold text-plum">
            3-Step Live Setup Wizard
          </h2>
          <SquishBadge tone="mint">
            <ShieldCheck className="h-3.5 w-3.5" />
            Zero Permanent Deletes
          </SquishBadge>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {SETUP_STEPS.map((s, idx) => (
            <motion.div
              key={s.step}
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.08, type: "spring", stiffness: 320, damping: 20 }}
              className="rounded-2xl border-2 border-plum/10 bg-white/85 p-4 space-y-2"
            >
              <div className="flex items-center justify-between">
                <SquishBadge tone={s.tone}>Step {s.step}</SquishBadge>
                <span className="text-plum/70">{s.icon}</span>
              </div>
              <h3 className="font-display text-base font-bold text-plum">
                {s.title}
              </h3>
              <p className="text-xs font-semibold text-plum/65 leading-relaxed">
                {s.desc}
              </p>
            </motion.div>
          ))}
        </div>
      </BouncyCard>

      {/* AI/Filtered Safe Audit Log */}
      <BouncyCard delay={0.1}>
        <div className="flex items-center justify-between gap-2 mb-4">
          <div>
            <h2 className="font-display text-xl font-bold text-plum">
              AI/Filtered Safe Digest
            </h2>
            <p className="text-xs font-semibold text-plum/60">
              Every filtered email is only labeled &amp; archived — rescue anything to VIP in one squish.
            </p>
          </div>
          <SquishBadge tone="mint">{filteredEmails.length} archived</SquishBadge>
        </div>

        {filteredEmails.length === 0 ? (
          <div className="rounded-2xl border-2 border-dashed border-plum/15 p-8 text-center">
            <CheckCircle2 className="h-8 w-8 mx-auto text-[#10A86B] mb-2" />
            <p className="font-display text-base font-bold text-plum">
              No emails in AI/Filtered yet!
            </p>
            <p className="text-xs text-plum/60 mt-1">
              Simulate a SaaS newsletter or prompt-injection spam email to see it appear safely here.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {filteredEmails.map((email) => (
              <div
                key={email.id}
                className="rounded-2xl border-2 border-plum/8 bg-white/90 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <SquishBadge tone="mint">AI/FILTERED</SquishBadge>
                    <SquishBadge tone="plum">
                      {email.stage_resolved.toUpperCase()}
                    </SquishBadge>
                    <span className="text-xs font-bold text-plum/55">
                      {Math.round(email.confidence * 100)}% conf
                    </span>
                  </div>
                  <h3 className="mt-1 font-display text-base font-bold text-plum truncate">
                    {email.subject}
                  </h3>
                  <p className="text-xs font-semibold text-plum/55 truncate">
                    {email.sender}
                  </p>
                  <p className="mt-1 text-xs font-medium text-plum/75">
                    {email.reason}
                  </p>
                </div>
                <JellyButton
                  variant="coral"
                  size="sm"
                  onClick={() => onRescue(email.id)}
                >
                  <LifeBuoy className="h-4 w-4" />
                  Rescue to VIP
                </JellyButton>
              </div>
            ))}
          </div>
        )}
      </BouncyCard>
    </div>
  );
}
