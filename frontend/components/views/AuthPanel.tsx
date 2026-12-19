"use client";

import React, { useEffect, useState } from "react";
import { LogOut, UserCheck, UserPlus } from "lucide-react";
import { BouncyCard, JellyButton, SquishBadge } from "@/components/jelly";
import { authClient } from "@/lib/auth/client";

interface AuthUser {
  id?: string;
  email: string;
  name?: string | null;
}

export function AuthPanel() {
  const [mode, setMode] = useState<"signup" | "signin">("signup");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const loadSession = async () => {
    setLoading(true);
    try {
      const { data } = await authClient.getSession();
      setUser(data?.user ?? null);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSession();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setMessage(null);
    try {
      if (mode === "signup") {
        const res = await authClient.signUp.email({
          email: email.trim(),
          password,
          name: name.trim() || email.split("@")[0],
        });
        if (res.error) {
          setError(res.error.message || "Sign up failed.");
          return;
        }
        setMessage("Account created! Loading your session...");
      } else {
        const res = await authClient.signIn.email({
          email: email.trim(),
          password,
        });
        if (res.error) {
          setError(res.error.message || "Invalid email or password.");
          return;
        }
        setMessage("Signed in!");
      }
      setPassword("");
      await loadSession();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication request failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignOut = async () => {
    setSubmitting(true);
    setError(null);
    setMessage(null);
    try {
      await authClient.signOut();
      setUser(null);
      setMessage("Signed out.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <BouncyCard className="max-w-lg mx-auto space-y-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-coral/20 text-[#A81D40]">
            {user ? <UserCheck className="h-5 w-5" /> : <UserPlus className="h-5 w-5" />}
          </span>
          <div>
            <h2 className="font-display text-xl font-bold text-plum">
              {user ? "Signed In" : mode === "signup" ? "Create Account" : "Welcome Back"}
            </h2>
            <p className="text-xs font-semibold text-plum/60">
              Powered by Neon Managed Better Auth
            </p>
          </div>
        </div>
        <SquishBadge tone={user ? "mint" : "blueberry"}>
          {user ? "AUTHENTICATED" : "NEON AUTH"}
        </SquishBadge>
      </div>

      {loading ? (
        <p className="text-sm font-bold text-plum/60">Checking session...</p>
      ) : user ? (
        <div className="space-y-4">
          <div className="rounded-2xl border-2 border-mint/40 bg-[#E8FDF4] p-4 space-y-1">
            <p className="font-display text-base font-bold text-plum">
              {user.name || "MailSquish User"}
            </p>
            <p className="text-sm font-semibold text-plum/75">{user.email}</p>
          </div>
          <JellyButton
            variant="coral"
            size="md"
            disabled={submitting}
            onClick={handleSignOut}
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </JellyButton>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div className="flex gap-2">
            <JellyButton
              type="button"
              size="sm"
              variant={mode === "signup" ? "blueberry" : "cream"}
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
            >
              Sign Up
            </JellyButton>
            <JellyButton
              type="button"
              size="sm"
              variant={mode === "signin" ? "blueberry" : "cream"}
              onClick={() => {
                setMode("signin");
                setError(null);
              }}
            >
              Sign In
            </JellyButton>
          </div>

          {mode === "signup" ? (
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Your name"
              className="w-full rounded-2xl border-2 border-plum/12 bg-white px-4 py-2.5 text-sm font-semibold text-plum focus:border-blueberry focus:outline-none"
            />
          ) : null}

          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="w-full rounded-2xl border-2 border-plum/12 bg-white px-4 py-2.5 text-sm font-semibold text-plum focus:border-blueberry focus:outline-none"
          />

          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password (min 8 characters)"
            className="w-full rounded-2xl border-2 border-plum/12 bg-white px-4 py-2.5 text-sm font-semibold text-plum focus:border-blueberry focus:outline-none"
          />

          <JellyButton
            type="submit"
            variant="mint"
            size="lg"
            className="w-full"
            disabled={submitting}
          >
            {submitting
              ? "Working..."
              : mode === "signup"
                ? "Create Account"
                : "Sign In"}
          </JellyButton>
        </form>
      )}

      {error ? (
        <div className="rounded-2xl border-2 border-coral/40 bg-[#FFE8EE] px-4 py-2.5 text-sm font-bold text-[#A81D40]">
          {error}
        </div>
      ) : null}
      {message ? (
        <div className="rounded-2xl border-2 border-mint/40 bg-[#E8FDF4] px-4 py-2.5 text-sm font-bold text-[#0A6E47]">
          {message}
        </div>
      ) : null}
    </BouncyCard>
  );
}
