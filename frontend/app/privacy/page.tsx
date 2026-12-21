import Link from "next/link";
import { LogoMark } from "@/components/ui";

export default function PrivacyPage() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16 space-y-6 text-fg">
      <div className="flex items-center gap-2.5">
        <LogoMark className="h-6 w-6" />
        <span className="text-sm font-semibold tracking-[-0.02em]">
          MailSquish
        </span>
      </div>

      <h1 className="text-2xl font-semibold tracking-[-0.02em]">
        Privacy Policy
      </h1>
      <p className="text-xs text-fg-muted">
        Effective date: December 22, 2026
      </p>

      <div className="space-y-4 text-sm leading-relaxed text-fg-secondary">
        <p>
          MailSquish is a calm personal inbox assistant for Gmail. When you sign
          in with Google, we ask only for your basic account info and permission
          to read and organize messages with labels.
        </p>
        <p>
          <strong className="text-fg">Never deletes your email:</strong>{" "}
          MailSquish never permanently deletes any message. Low-priority mail is
          only given the{" "}
          <span className="font-medium text-fg">MailSquish/Cleaned</span> label
          and — only after you turn off Safe Mode — moved out of your Inbox.
        </p>
        <p>
          <strong className="text-fg">Private &amp; encrypted:</strong> Your
          Google connection is stored securely and encrypted at rest. Message
          previews are used solely to summarize your emails and keep important
          ones easy to spot.
        </p>
        <p>
          <strong className="text-fg">You stay in control:</strong> You can pause
          MailSquish, sign out anytime, or disconnect access from your{" "}
          <a
            href="https://myaccount.google.com/permissions"
            target="_blank"
            rel="noreferrer"
            className="text-accent underline"
          >
            Google Account Permissions
          </a>
          .
        </p>
      </div>

      <div className="pt-4 border-t border-border-hairline">
        <Link
          href="/"
          className="text-xs font-medium text-accent hover:underline"
        >
          ← Back to MailSquish
        </Link>
      </div>
    </main>
  );
}
