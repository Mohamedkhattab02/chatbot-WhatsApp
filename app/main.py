from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from app.bot import LangChainBot, MessageProcessor
from app.config import Settings, get_settings
from app.legal import data_deletion_html, privacy_html, terms_html
from app.storage import ConversationStore
from app.whatsapp import WhatsAppClient, extract_messages, verify_meta_signature


MAX_WEBHOOK_BYTES = 1_000_000
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    langsmith_enabled = settings.configure_langsmith_environment()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    store = ConversationStore(
        settings.database_url, settings.max_stored_messages_per_user
    )
    whatsapp = WhatsAppClient(
        access_token=settings.whatsapp_access_token,
        phone_number_id=settings.whatsapp_phone_number_id,
        api_version=settings.whatsapp_api_version,
    )
    bot = LangChainBot(settings, store)
    processor = MessageProcessor(settings, store, bot, whatsapp)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        missing = settings.missing_configuration()
        logger.info("=" * 64)
        logger.info("WhatsApp LangChain Bot is starting")
        logger.info("Environment: %s", settings.app_env)
        logger.info("OpenAI model: %s", settings.openai_model)
        logger.info(
            "LangSmith tracing: %s%s",
            "enabled" if langsmith_enabled else "disabled",
            (
                f" (project={settings.langsmith_project})"
                if langsmith_enabled
                else ""
            ),
        )
        logger.info("WhatsApp Graph API: %s", settings.whatsapp_api_version)
        logger.info("WhatsApp Phone Number ID: %s", settings.whatsapp_phone_number_id)
        logger.info("Webhook endpoint: /webhook/whatsapp")
        logger.info(
            "Webhook signature verification: %s",
            "enabled" if settings.verify_webhook_signature else "DISABLED",
        )
        if missing:
            logger.error("Missing configuration: %s", ", ".join(missing))
        else:
            logger.info("Configuration check: OK (all required variables are set)")
        store.initialize()
        logger.info("Database initialization: OK")
        logger.info("Bot startup complete; waiting for WhatsApp webhooks")
        logger.info("=" * 64)
        yield
        logger.info("WhatsApp LangChain Bot is shutting down")
        await whatsapp.close()
        store.close()

    application = FastAPI(
        title="WhatsApp LangChain Bot",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )

    @application.get("/", response_class=JSONResponse)
    async def root() -> dict[str, str]:
        return {
            "service": "WhatsApp LangChain Bot",
            "status": "running",
            "health": "/health",
            "webhook": "/webhook/whatsapp",
        }

    @application.get("/health", response_class=JSONResponse)
    async def health() -> JSONResponse:
        missing = settings.missing_configuration()
        logger.info(
            "Health check requested; status=%s",
            "ok" if not missing else "configuration_required",
        )
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok" if not missing else "configuration_required",
                "missing_environment_variables": missing,
            },
        )

    @application.get("/privacy", response_class=HTMLResponse)
    async def privacy_policy() -> HTMLResponse:
        return HTMLResponse(privacy_html(settings.contact_email))

    @application.get("/terms", response_class=HTMLResponse)
    async def terms_of_service() -> HTMLResponse:
        return HTMLResponse(terms_html(settings.contact_email))

    @application.get("/data-deletion", response_class=HTMLResponse)
    async def data_deletion() -> HTMLResponse:
        return HTMLResponse(data_deletion_html(settings.contact_email))

    @application.get("/webhook/whatsapp", response_class=PlainTextResponse)
    async def verify_webhook(
        hub_mode: str | None = Query(default=None, alias="hub.mode"),
        hub_verify_token: str | None = Query(
            default=None, alias="hub.verify_token"
        ),
        hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    ) -> PlainTextResponse:
        logger.info("Meta webhook verification request received; mode=%s", hub_mode)
        if (
            hub_mode == "subscribe"
            and hub_verify_token == settings.whatsapp_verify_token
            and hub_challenge is not None
        ):
            logger.info("Meta webhook verification: SUCCESS")
            return PlainTextResponse(hub_challenge, status_code=200)
        logger.warning("Meta webhook verification: FAILED")
        raise HTTPException(status_code=403, detail="Webhook verification failed")

    @application.post("/webhook/whatsapp", response_class=JSONResponse)
    async def receive_webhook(
        request: Request,
        background_tasks: BackgroundTasks,
        x_hub_signature_256: str | None = Header(default=None),
    ) -> JSONResponse:
        body = await request.body()
        logger.info(
            "WhatsApp webhook POST received; bytes=%d signature_present=%s",
            len(body),
            bool(x_hub_signature_256),
        )
        if len(body) > MAX_WEBHOOK_BYTES:
            logger.warning("Rejected oversized WhatsApp webhook")
            raise HTTPException(status_code=413, detail="Webhook payload is too large")

        if settings.verify_webhook_signature and not verify_meta_signature(
            body, x_hub_signature_256, settings.meta_app_secret
        ):
            logger.warning("WhatsApp webhook signature: INVALID")
            raise HTTPException(status_code=401, detail="Invalid webhook signature")
        logger.info("WhatsApp webhook signature: OK")

        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid webhook payload")

        messages = extract_messages(payload)
        logger.info("WhatsApp webhook parsed; inbound_messages=%d", len(messages))
        for message in messages:
            logger.info(
                "Queueing message id=%s type=%s",
                message.message_id,
                message.message_type,
            )
            background_tasks.add_task(processor.process, message)

        # Meta expects a fast 200 response; model work runs after the response.
        return JSONResponse({"status": "accepted", "messages": len(messages)})

    return application


app = create_app()
