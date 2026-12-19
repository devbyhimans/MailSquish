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
      <p className="text-xs font-mono text-fg-muted">
        Effective date: December 20, 2026
      </p>

      <div className="space-y-4 text-sm leading-relaxed text-fg-secondary">
        <p>
          MailSquish is a personal AI Gmail triage tool. When you sign in with
          Google, we request only your basic profile (<code className="font-mono text-xs text-fg">openid email profile</code>)
          and Gmail label/read access (<code className="font-mono text-xs text-fg">gmail.modify</code>).
        </p>
        <p>
          <strong className="text-fg">No Permanent Deletes:</strong> MailSquish
          never calls <code className="font-mono text-xs text-fg">messages.delete</code> and
          never permanently deletes your email. Low-priority mail is only labeled{" "}
          <code className="font-mono text-xs text-fg">AI/Filtered</code> and removed from Inbox.
        </p>
        <p>
          <strong className="text-fg">Security &amp; Encryption:</strong> Google
          OAuth tokens are encrypted at rest using AES-256-GCM. Authentication
          uses signed <code className="font-mono text-xs text-fg">HttpOnly</code> session cookies.
          Email content is stripped of HTML/scripts and processed solely for
          triage classification.
        </p>
        <p>
          <strong className="text-fg">Revoking Access:</strong> You can sign out
          anytime or revoke MailSquish from your{" "}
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
