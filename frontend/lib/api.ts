import type {
  AuthUser,
  HealthStatus,
  OverviewStats,
  ProcessedEmail,
  RuleAction,
  RulePatternType,
  SenderRule,
  SimulateResponse,
  SimulatorPreset,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "";

function buildUrl(path: string): string {
  // When using Next.js reverse-proxy rewrites (NEXT_PUBLIC_API_URL unset),
  // map /api/* -> /api/v1/* while keeping /auth/* and /health directly.
  if (!API_BASE) {
    if (path.startsWith("/api/")) {
      return `/api/v1/${path.slice(5)}`;
    }
    return path;
  }
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(buildUrl(path), {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text || res.statusText || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export const authApi = {
  googleLoginUrl: () => buildUrl("/auth/google"),
  health: () => apiFetch<HealthStatus>("/health"),
  me: () => apiFetch<AuthUser>("/auth/me"),
  logout: () => apiFetch<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  demoLogin: () =>
    apiFetch<{ ok: boolean; user: AuthUser }>("/auth/demo-login", {
      method: "POST",
    }),
};

export const api = {
  getOverview: () => apiFetch<OverviewStats>("/api/overview"),
  listProcessed: (bucket?: string) =>
    apiFetch<ProcessedEmail[]>(
      bucket
        ? `/api/processed-emails?bucket=${encodeURIComponent(bucket)}`
        : "/api/processed-emails"
    ),
  rescueEmail: (processedId: string) =>
    apiFetch<{ ok: boolean; email: ProcessedEmail; rule: SenderRule }>(
      `/api/processed-emails/${encodeURIComponent(processedId)}/rescue`,
      { method: "POST" }
    ),
  getInterests: () =>
    apiFetch<{ interests_prompt: string }>("/api/settings/interests"),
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
  getTelegramLinkUrl: () =>
    apiFetch<{
      url: string;
      bot_username: string;
      command: string;
      expires_in_seconds: number;
    }>("/api/telegram/link-url"),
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
