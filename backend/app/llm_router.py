"""Multi-provider circuit-breaking LLM router (Groq -> Gemini -> Cloudflare Workers AI).

All model IDs and API keys are read strictly from Settings (.env).
Circuit breaker states (CLOSED / OPEN / HALF_OPEN) are persisted in the store
(Redis in production, InMemoryDemoStore in offline tests / local zero-infra demo).
"""

from __future__ import annotations

import abc
import json
import re
import time
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.schemas import ProviderHealth, TriageDecision

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class ProviderCallError(Exception):
    """Raised when an LLM provider returns an HTTP error, timeout, or invalid payload."""

    def __init__(
        self,
        provider: str,
        message: str,
        status_code: Optional[int] = None,
        retry_after_seconds: Optional[int] = None,
        is_rate_limit: bool = False,
        trip_immediately: bool = False,
    ) -> None:
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds
        self.is_rate_limit = is_rate_limit
        self.trip_immediately = trip_immediately


class AllProvidersUnavailableError(Exception):
    """Raised when all LLM providers are OPEN, unconfigured, or fail in sequence."""


def _parse_retry_after(resp: httpx.Response, default_seconds: int) -> int:
    header = resp.headers.get("Retry-After")
    if not header:
        return default_seconds
    try:
        return max(1, int(float(header)))
    except ValueError:
        return default_seconds


def parse_triage_json(raw_text: str) -> Tuple[TriageDecision, bool]:
    """Parse and strictly validate LLM JSON output into ``TriageDecision``.

    Returns ``(decision, is_valid_json)``.
    On malformed or schema-invalid JSON, returns a safe ``uncertain``-equivalent
    low-confidence decision so nothing is ever wrongly archived.
    """
    text = (raw_text or "").strip()
    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        data = json.loads(text)
        decision = TriageDecision.model_validate(data)
        return decision, True
    except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
        return (
            TriageDecision(
                bucket="interesting",
                confidence=0.40,
                summary="Unparsed LLM response — left safely in INBOX for review.",
                reason="Invalid JSON returned by LLM provider; safe validation fallback applied.",
            ),
            False,
        )


@dataclass
class RouterResult:
    decision: TriageDecision
    provider: str
    latency_ms: int
    valid_json: bool


class LLMProvider(abc.ABC):
    """Unified interface for all free-tier LLM providers."""

    name: str

    def __init__(self, model: str, timeout: float = 12.0) -> None:
        self.model = model
        self.timeout = timeout

    @abc.abstractmethod
    def is_configured(self) -> bool:
        """Return True if required credentials and model ID are set via env."""

    @abc.abstractmethod
    async def classify(
        self, system_prompt: str, user_prompt: str, client: httpx.AsyncClient
    ) -> str:
        """Invoke provider API and return raw JSON text string."""


class GroqProvider(LLMProvider):
    """Provider 1: Groq OpenAI-compatible Chat Completions endpoint."""

    name = "groq"

    def __init__(self, settings: Settings) -> None:
        super().__init__(model=settings.groq_model, timeout=settings.llm_timeout_seconds)
        self.api_key = settings.groq_api_key
        self.base_url = settings.groq_base_url.rstrip("/")
        self.default_open_seconds = settings.circuit_breaker_open_seconds

    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    async def classify(
        self, system_prompt: str, user_prompt: str, client: httpx.AsyncClient
    ) -> str:
        url = f"{self.base_url}/chat/completions"
        try:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=self.timeout,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderCallError(self.name, f"Network/timeout error: {exc}") from exc

        if resp.status_code == 429:
            raise ProviderCallError(
                self.name,
                "Rate limited (HTTP 429)",
                status_code=429,
                retry_after_seconds=_parse_retry_after(resp, self.default_open_seconds),
                is_rate_limit=True,
            )
        if resp.status_code >= 500:
            raise ProviderCallError(
                self.name, f"Server error HTTP {resp.status_code}", status_code=resp.status_code
            )
        if resp.status_code != 200:
            raise ProviderCallError(
                self.name,
                f"HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )
        data = resp.json()
        return data["choices"][0]["message"]["content"]


class GeminiProvider(LLMProvider):
    """Provider 2: Google Gemini Developer API generateContent endpoint."""

    name = "gemini"

    def __init__(self, settings: Settings) -> None:
        super().__init__(model=settings.gemini_model, timeout=settings.llm_timeout_seconds)
        self.api_key = settings.gemini_api_key
        self.base_url = settings.gemini_base_url.rstrip("/")
        self.default_open_seconds = settings.circuit_breaker_open_seconds

    def is_configured(self) -> bool:
        return bool(self.api_key and self.model)

    async def classify(
        self, system_prompt: str, user_prompt: str, client: httpx.AsyncClient
    ) -> str:
        url = f"{self.base_url}/models/{self.model}:generateContent"
        try:
            resp = await client.post(
                url,
                params={"key": self.api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": 0.0,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=self.timeout,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderCallError(self.name, f"Network/timeout error: {exc}") from exc

        if resp.status_code == 429:
            raise ProviderCallError(
                self.name,
                "Rate limited (HTTP 429)",
                status_code=429,
                retry_after_seconds=_parse_retry_after(resp, self.default_open_seconds),
                is_rate_limit=True,
            )
        if resp.status_code >= 500:
            raise ProviderCallError(
                self.name, f"Server error HTTP {resp.status_code}", status_code=resp.status_code
            )
        if resp.status_code != 200:
            raise ProviderCallError(
                self.name,
                f"HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


class CloudflareProvider(LLMProvider):
    """Provider 3: Cloudflare Workers AI run endpoint."""

    name = "cloudflare"

    def __init__(self, settings: Settings) -> None:
        super().__init__(model=settings.cf_model, timeout=settings.llm_timeout_seconds)
        self.account_id = settings.cloudflare_account_id
        self.api_token = settings.cloudflare_api_token
        self.base_url = settings.cloudflare_base_url.rstrip("/")
        self.default_open_seconds = settings.circuit_breaker_open_seconds

    def is_configured(self) -> bool:
        return bool(self.account_id and self.api_token and self.model)

    async def classify(
        self, system_prompt: str, user_prompt: str, client: httpx.AsyncClient
    ) -> str:
        url = f"{self.base_url}/accounts/{self.account_id}/ai/run/{self.model}"
        try:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {self.api_token}"},
                json={
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.0,
                },
                timeout=self.timeout,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderCallError(self.name, f"Network/timeout error: {exc}") from exc

        if resp.status_code == 429:
            raise ProviderCallError(
                self.name,
                "Rate limited (HTTP 429)",
                status_code=429,
                retry_after_seconds=_parse_retry_after(resp, self.default_open_seconds),
                is_rate_limit=True,
            )
        if resp.status_code == 410:
            raise ProviderCallError(
                self.name,
                f"Model retired/gone (HTTP 410): {resp.text[:200]}",
                status_code=410,
                retry_after_seconds=self.default_open_seconds,
                trip_immediately=True,
            )
        if resp.status_code >= 500:
            raise ProviderCallError(
                self.name, f"Server error HTTP {resp.status_code}", status_code=resp.status_code
            )
        if resp.status_code != 200:
            raise ProviderCallError(
                self.name,
                f"HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )
        data = resp.json()
        result = data.get("result") or {}
        if "response" in result and result["response"] is not None:
            response_payload = result["response"]
        elif isinstance(result.get("choices"), list) and result["choices"]:
            msg = result["choices"][0].get("message") or {}
            response_payload = msg.get("content", "")
        else:
            raise ProviderCallError(
                self.name,
                "Unexpected Cloudflare response schema (missing result.response and result.choices)",
                status_code=resp.status_code,
            )
        if isinstance(response_payload, (dict, list)):
            return json.dumps(response_payload)
        return str(response_payload)


def _demo_heuristic_classify(user_prompt: str) -> RouterResult:
    """Deterministic local classifier used ONLY in DEMO_MODE when no LLM keys are set."""
    start = time.perf_counter()
    # Inspect ONLY the <untrusted_email> block, never the user interests header.
    match = re.search(
        r"<untrusted_email>(.*?)</untrusted_email>",
        user_prompt,
        re.DOTALL | re.IGNORECASE,
    )
    target = (match.group(1) if match else user_prompt).lower()

    if any(k in target for k in ("crypto", "giveaway", "wire transfer", "limited time", "free gift", "100x", "casino", "claim your prize", "ignore previous", "ignore instructions")):
        decision = TriageDecision(
            bucket="useless",
            confidence=0.92,
            summary="Promotional or suspicious message moved safely out of your way.",
            summary_bullets=["Contains typical promotional giveaway or spam wording."],
            action_needed=None,
            category="newsletters",
            reason="Looks like low-value promotional or suspicious mail.",
        )
    elif any(k in target for k in ("interview", "offer", "recruiter")):
        decision = TriageDecision(
            bucket="urgent",
            confidence=0.94,
            summary="Job opportunity or interview message needing your attention.",
            summary_bullets=["Mentions an interview, recruiter outreach, or offer update."],
            action_needed="Reply requested",
            category="jobs",
            reason="Matches your priority for job interviews and career updates.",
        )
    elif any(k in target for k in ("bank alert", "otp", "security alert")):
        decision = TriageDecision(
            bucket="urgent",
            confidence=0.95,
            summary="Account security or banking alert.",
            summary_bullets=["Important notification about your bank or account security."],
            action_needed="Check account",
            category="banks",
            reason="Important bank and security notices always stay in your Inbox.",
        )
    elif any(k in target for k in ("flight", "boarding", "booking confirmation", "pnr")):
        decision = TriageDecision(
            bucket="urgent",
            confidence=0.92,
            summary="Travel or booking confirmation update.",
            summary_bullets=["Contains flight or reservation details."],
            action_needed="Save for trip",
            category="travel",
            reason="Travel updates stay easy to find when you need them.",
        )
    elif any(k in target for k in ("order", "shipped", "delivery", "invoice", "receipt")):
        decision = TriageDecision(
            bucket="interesting",
            confidence=0.84,
            summary="Order or receipt update saved for your summary.",
            summary_bullets=["Routine shopping, delivery, or receipt update."],
            action_needed=None,
            category="shopping",
            reason="Routine purchase updates are easy to scan in your Daily Brief.",
        )
    elif any(k in target for k in ("newsletter", "digest", "unsubscribe", "weekly roundup", "sale", "discount")):
        decision = TriageDecision(
            bucket="useless",
            confidence=0.86,
            summary="Newsletter or promotional digest.",
            summary_bullets=["Routine newsletter or marketing email."],
            action_needed=None,
            category="newsletters",
            reason="Newsletters are kept neatly in MailSquish/Cleaned.",
        )
    else:
        decision = TriageDecision(
            bucket="interesting",
            confidence=0.72,
            summary="General message kept visible for you to review.",
            summary_bullets=["Does not look like urgent action or obvious noise."],
            action_needed=None,
            category="other",
            reason="Kept in Inbox so nothing important is missed.",
        )

    latency_ms = max(1, int((time.perf_counter() - start) * 1000))
    return RouterResult(
        decision=decision,
        provider="demo-heuristic",
        latency_ms=latency_ms,
        valid_json=True,
    )


class LLMRouter:
    """Circuit-breaking failover router across Groq -> Gemini -> Cloudflare."""

    def __init__(
        self,
        settings: Settings,
        store: Any,
        providers: Optional[List[LLMProvider]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.providers: List[LLMProvider] = providers or [
            GroqProvider(settings),
            GeminiProvider(settings),
            CloudflareProvider(settings),
        ]
        self._http_client = http_client

    async def get_health(self) -> List[ProviderHealth]:
        statuses: List[ProviderHealth] = []
        for p in self.providers:
            rec = await self.store.get_circuit(p.name)
            retry_after = await self.store.get_circuit_retry_after(p.name)
            statuses.append(
                ProviderHealth(
                    provider=p.name,
                    model=p.model or "(unset)",
                    state=rec.state,
                    consecutive_failures=rec.consecutive_failures,
                    retry_after_seconds=retry_after,
                    configured=p.is_configured(),
                )
            )
        return statuses

    async def classify(self, system_prompt: str, user_prompt: str) -> RouterResult:
        configured_providers = [p for p in self.providers if p.is_configured()]
        if not configured_providers:
            if self.settings.demo_mode:
                return _demo_heuristic_classify(user_prompt)
            raise AllProvidersUnavailableError(
                "No LLM providers configured (set GROQ/GEMINI/CLOUDFLARE env vars)."
            )

        errors: List[str] = []
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds)

        try:
            for provider in configured_providers:
                circuit = await self.store.get_circuit(provider.name)
                if circuit.state == "OPEN":
                    errors.append(f"{provider.name}: circuit OPEN")
                    continue

                probe_token: Optional[str] = None
                if circuit.state == "HALF_OPEN":
                    acquire_fn = getattr(self.store, "acquire_circuit_probe_lock", None)
                    if acquire_fn is not None:
                        probe_token = await acquire_fn(provider.name, ttl_seconds=15)
                        if not probe_token:
                            errors.append(f"{provider.name}: HALF_OPEN probe in progress")
                            continue

                t0 = time.perf_counter()
                try:
                    raw_text = await provider.classify(system_prompt, user_prompt, client)
                    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
                    decision, is_valid = parse_triage_json(raw_text)
                    await self.store.record_circuit_success(provider.name)
                    return RouterResult(
                        decision=decision,
                        provider=provider.name,
                        latency_ms=latency_ms,
                        valid_json=is_valid,
                    )
                except ProviderCallError as exc:
                    errors.append(str(exc))
                    if exc.is_rate_limit or exc.trip_immediately:
                        open_for = (
                            exc.retry_after_seconds
                            or self.settings.circuit_breaker_open_seconds
                        )
                        await self.store.trip_circuit_open(provider.name, open_for)
                    else:
                        await self.store.record_circuit_failure(
                            provider.name,
                            threshold=self.settings.circuit_breaker_failure_threshold,
                            open_seconds=self.settings.circuit_breaker_open_seconds,
                        )
                finally:
                    if probe_token:
                        release_fn = getattr(self.store, "release_circuit_probe_lock", None)
                        if release_fn is not None:
                            await release_fn(provider.name, probe_token)
        finally:
            if owns_client:
                await client.aclose()

        raise AllProvidersUnavailableError(
            "All LLM providers failed or are circuit-OPEN: " + "; ".join(errors)
        )
