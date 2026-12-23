"""MailSquish FastAPI entrypoint — slim app factory wiring middleware, pooled HTTP, worker, and routers."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db import InMemoryDemoStore, create_store
from app.gmail_client import GmailClient
from app.llm_router import LLMRouter
from app.logging_utils import configure_structured_logging, request_id_ctx
from app.routers import auth, cron, emails, settings as settings_router, webhooks
from app.telegram import TelegramNotifier
from app.worker import TriageWorker

logger = logging.getLogger("mailsquish.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = getattr(app.state, "settings", get_settings())
    configure_structured_logging(settings.log_level)
    settings.validate_production_secrets()

    limits = httpx.Limits(max_connections=50, max_keepalive_connections=20)
    http_client = httpx.AsyncClient(limits=limits, timeout=15.0)
    app.state.http_client = http_client

    if not hasattr(app.state, "store") or app.state.store is None:
        store_or_coro = create_store(settings)
        app.state.store = (
            await store_or_coro if asyncio.iscoroutine(store_or_coro) else store_or_coro
        )
    store = app.state.store

    if settings.demo_mode:
        await store.ensure_demo_user()

    if not hasattr(app.state, "llm_router") or app.state.llm_router is None:
        app.state.llm_router = LLMRouter(
            settings=settings, store=store, http_client=http_client
        )

    if not hasattr(app.state, "telegram_notifier") or app.state.telegram_notifier is None:
        app.state.telegram_notifier = TelegramNotifier(
            settings=settings, http_client=http_client
        )

    if not hasattr(app.state, "gmail_client_factory") or app.state.gmail_client_factory is None:
        app.state.gmail_client_factory = lambda access_token: GmailClient(
            access_token, http_client=http_client
        )

    worker_instance: Optional[TriageWorker] = None
    worker_task: Optional[asyncio.Task[None]] = None
    if settings.run_embedded_worker:
        worker_instance = TriageWorker(
            store=store,
            llm_router=app.state.llm_router,
            settings=settings,
            telegram_notifier=app.state.telegram_notifier,
            gmail_client_factory=app.state.gmail_client_factory,
            http_client=http_client,
        )
        worker_task = asyncio.create_task(worker_instance.run_forever())
        app.state.embedded_worker = worker_instance
        logger.info("Embedded async triage worker started")
    else:
        app.state.embedded_worker = None

    yield

    if worker_instance is not None and worker_task is not None:
        worker_instance.stop()
        try:
            await asyncio.wait_for(worker_task, timeout=5.0)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            worker_task.cancel()

    if hasattr(app.state, "store") and app.state.store is not None:
        await app.state.store.close()
    await http_client.aclose()


def create_app(
    settings_override: Optional[Settings] = None,
    store_override: Any = None,
    llm_router_override: Optional[LLMRouter] = None,
    gmail_client_factory_override: Any = None,
    telegram_notifier_override: Optional[TelegramNotifier] = None,
) -> FastAPI:
    settings = settings_override or get_settings()
    application = FastAPI(
        title="MailSquish API",
        version="2.1.0",
        description="Push-driven AI Gmail triage API with hardened multi-tenant cookie auth.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def attach_request_id(request: Request, call_next):
        req_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)

    application.state.settings = settings
    if store_override is not None:
        application.state.store = store_override
    if llm_router_override is not None:
        application.state.llm_router = llm_router_override
    if gmail_client_factory_override is not None:
        application.state.gmail_client_factory = gmail_client_factory_override
    if telegram_notifier_override is not None:
        application.state.telegram_notifier = telegram_notifier_override

    @application.api_route("/", methods=["GET", "HEAD"])
    async def root() -> Dict[str, str]:
        return {"status": "ok", "service": "mailsquish-api", "health": "/health"}

    @application.get("/health")
    async def health(request: Request) -> Dict[str, Any]:
        cfg: Settings = getattr(request.app.state, "settings", get_settings())
        store = request.app.state.store
        if isinstance(store, InMemoryDemoStore):
            store_type = "in_memory"
        elif getattr(store, "is_neon", False):
            store_type = (
                "neon_postgres"
                if not getattr(store, "redis_connected", False)
                else "neon_postgres_redis"
            )
        else:
            store_type = "postgres_redis"
        payload: Dict[str, Any] = {
            "status": "ok",
            "service": "mailsquish-api",
            "demo_mode": cfg.demo_mode,
            "store_type": store_type,
            "embedded_worker": bool(cfg.run_embedded_worker),
        }
        if cfg.neon_branch:
            payload["neon_branch"] = cfg.neon_branch
        return payload

    application.include_router(auth.router)
    application.include_router(webhooks.router)
    application.include_router(cron.router)
    application.include_router(emails.router)
    application.include_router(settings_router.router)

    return application


app = create_app()
