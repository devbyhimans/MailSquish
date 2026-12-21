import type {
  AuthUser,
  HealthStatus,
  OverviewStats,
  PauseMode,
  PreviewRecentResponse,
  ProcessedEmail,
  RuleAction,
  RulePatternType,
  SenderRule,
  UserSettingsUpdate,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "";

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
  moveEmail: (emailId: string, destination: "inbox" | "cleaned") =>
    apiFetch<{ ok: boolean; email: ProcessedEmail }>(
      `/api/emails/${encodeURIComponent(emailId)}/move`,
      {
        method: "POST",
        body: JSON.stringify({ destination }),
      }
    ),
  updateSettings: (payload: UserSettingsUpdate) =>
    apiFetch<AuthUser>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  pause: (mode: PauseMode) =>
    apiFetch<AuthUser>("/api/pause", {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  previewRecent: () =>
    apiFetch<PreviewRecentResponse>("/api/preview-recent", {
      method: "POST",
    }),
  listRules: () => apiFetch<SenderRule[]>("/api/rules"),
  addRule: (payload: {
    pattern: string;
    pattern_type: RulePatternType;
    action: RuleAction;
    label?: string | null;
  }) =>
    apiFetch<SenderRule>("/api/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteRule: (ruleId: string) =>
    apiFetch<{ deleted: boolean }>(`/api/rules/${encodeURIComponent(ruleId)}`, {
      method: "DELETE",
    }),
  getTelegramLinkUrl: () =>
    apiFetch<{
      url: string;
      bot_username: string;
      command: string;
      expires_in_seconds: number;
    }>("/api/telegram/link-url"),
};
