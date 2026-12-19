import { authClient } from "./auth/client";
import type {
  OverviewStats,
  ProcessedEmail,
  RuleAction,
  RulePatternType,
  SenderRule,
  SimulateResponse,
  SimulatorPreset,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function getBearerHeader(): Promise<Record<string, string>> {
  if (typeof window === "undefined") return {};
  try {
    const session = await authClient.getSession();
    if (!session?.data?.user) return {};
    const res = await authClient.token();
    const token = res?.data?.token;
    if (token) return { Authorization: `Bearer ${token}` };
  } catch {
    // No active Neon Auth session
  }
  return {};
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const authHeader = await getBearerHeader();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeader,
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${text || res.statusText}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getOverview: () => apiFetch<OverviewStats>("/api/overview"),
  listProcessed: (bucket?: string) =>
    apiFetch<ProcessedEmail[]>(
      bucket ? `/api/processed-emails?bucket=${encodeURIComponent(bucket)}` : "/api/processed-emails"
    ),
  rescueEmail: (processedId: string) =>
    apiFetch<{ ok: boolean; email: ProcessedEmail; rule: SenderRule }>(
      `/api/processed-emails/${encodeURIComponent(processedId)}/rescue`,
      { method: "POST" }
    ),
  getInterests: () => apiFetch<{ interests_prompt: string }>("/api/settings/interests"),
  updateInterests: (interests_prompt: string) =>
    apiFetch<{ interests_prompt: string }>("/api/settings/interests", {
      method: "PUT",
      body: JSON.stringify({ interests_prompt }),
    }),
  listRules: () => apiFetch<SenderRule[]>("/api/rules"),
  addRule: (payload: {
    pattern: string;
    pattern_type: RulePatternType;
    action: RuleAction;
  }) =>
    apiFetch<SenderRule>("/api/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteRule: (ruleId: string) =>
    apiFetch<{ deleted: boolean }>(`/api/rules/${encodeURIComponent(ruleId)}`, {
      method: "DELETE",
    }),
  resetRouter: () =>
    apiFetch<{ ok: boolean }>("/api/router/reset", { method: "POST" }),
  simulateEmail: (payload: {
    preset?: SimulatorPreset;
    sender?: string;
    subject?: string;
    body_html?: string;
    headers?: Record<string, string>;
  }) =>
    apiFetch<SimulateResponse>("/api/simulate-email", {
      method: "POST",
      body: JSON.stringify({ ...payload, process_immediately: true }),
    }),
};
