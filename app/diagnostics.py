from __future__ import annotations

import asyncio
import sys

import httpx
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import Client as LangSmithClient

from app.bot import LangChainBot
from app.config import get_settings
from app.storage import ConversationStore
from app.whatsapp import WhatsAppClient


def show(status: str, message: str) -> None:
    print(f"[{status}] {message}", flush=True)


async def run() -> int:
    settings = get_settings()
    langsmith_enabled = settings.configure_langsmith_environment()
    failures = 0

    print("\nWhatsApp LangChain Bot - live diagnostics")
    print("=" * 52)

    missing = settings.missing_configuration()
    if missing:
        show("FAIL", "Missing environment variables: " + ", ".join(missing))
        return 1
    show(" OK ", "All required environment variables are set")
    show("INFO", f"OpenAI model: {settings.openai_model}")
    show("INFO", f"WhatsApp Graph API: {settings.whatsapp_api_version}")
    show("INFO", f"Phone Number ID: {settings.whatsapp_phone_number_id}")
    show("INFO", f"WABA ID: {settings.whatsapp_business_account_id}")
    show("INFO", f"Meta App ID: {settings.meta_app_id or 'not configured'}")
    show(
        "INFO",
        "LangSmith tracing: "
        + (
            f"enabled (project={settings.langsmith_project})"
            if langsmith_enabled
            else "disabled"
        ),
    )

    store = ConversationStore(
        settings.database_url, settings.max_stored_messages_per_user
    )
    whatsapp = WhatsAppClient(
        settings.whatsapp_access_token,
        settings.whatsapp_phone_number_id,
        settings.whatsapp_api_version,
    )
    try:
        try:
            store.initialize()
            show(" OK ", "Database connection and schema")
        except Exception as exc:
            failures += 1
            show("FAIL", f"Database: {type(exc).__name__}: {exc}")

        try:
            phone = await whatsapp.get_phone_status()
            display = phone.get("display_phone_number", "not returned")
            name = phone.get("verified_name", "not returned")
            quality = phone.get("quality_rating", "not returned")
            show(
                " OK ",
                "Meta token and Phone Number ID "
                f"(number={display}, name={name}, quality={quality})",
            )
        except httpx.HTTPStatusError as exc:
            failures += 1
            body = exc.response.text[:500]
            show(
                "FAIL",
                f"Meta API returned HTTP {exc.response.status_code}: {body}",
            )
        except Exception as exc:
            failures += 1
            show("FAIL", f"Meta API: {type(exc).__name__}: {exc}")

        try:
            subscribed_apps = await whatsapp.get_subscribed_apps(
                settings.whatsapp_business_account_id
            )
            if subscribed_apps:
                app_ids = []
                for item in subscribed_apps:
                    app_data = item.get("whatsapp_business_api_data", item)
                    if isinstance(app_data, dict):
                        app_ids.append(str(app_data.get("id", "unknown")))
                show(
                    " OK ",
                    "WABA webhook app subscription exists "
                    f"(app IDs: {', '.join(app_ids)})",
                )
                if settings.meta_app_id and settings.meta_app_id not in app_ids:
                    failures += 1
                    show(
                        "FAIL",
                        "The WABA is subscribed to a different Meta app than "
                        f"META_APP_ID={settings.meta_app_id}",
                    )
            else:
                show(
                    "WARN",
                    "No app is subscribed to this WABA yet; configure the webhook "
                    "and subscribe to the messages field in Meta",
                )
        except httpx.HTTPStatusError as exc:
            show(
                "WARN",
                "Could not inspect WABA app subscription; "
                f"Meta returned HTTP {exc.response.status_code}",
            )
        except Exception as exc:
            show(
                "WARN",
                f"Could not inspect WABA app subscription: {type(exc).__name__}",
            )

        if settings.meta_app_id and settings.meta_app_secret:
            app_access_token = f"{settings.meta_app_id}|{settings.meta_app_secret}"
            try:
                async with httpx.AsyncClient(
                    timeout=30,
                    headers={"Authorization": f"Bearer {app_access_token}"},
                ) as meta_client:
                    response = await meta_client.get(
                        f"https://graph.facebook.com/{settings.whatsapp_api_version}/"
                        f"{settings.meta_app_id}/subscriptions"
                    )
                    response.raise_for_status()
                    payload = response.json()
                    subscriptions = (
                        payload.get("data", []) if isinstance(payload, dict) else []
                    )
                    whatsapp_subscriptions = [
                        item
                        for item in subscriptions
                        if isinstance(item, dict)
                        and item.get("object") == "whatsapp_business_account"
                    ]
                    if not whatsapp_subscriptions:
                        failures += 1
                        show(
                            "FAIL",
                            "Meta app has no whatsapp_business_account webhook subscription",
                        )
                    for subscription in whatsapp_subscriptions:
                        callback = subscription.get("callback_url", "not returned")
                        active = subscription.get("active", "not returned")
                        field_names = [
                            str(field.get("name"))
                            for field in subscription.get("fields", [])
                            if isinstance(field, dict) and field.get("name")
                        ]
                        show("INFO", f"Registered callback URL: {callback}")
                        show("INFO", f"Webhook active: {active}")
                        if "messages" in field_names:
                            show(" OK ", "Webhook field messages is subscribed")
                        else:
                            failures += 1
                            show(
                                "FAIL",
                                "Webhook field messages is NOT subscribed "
                                f"(fields: {', '.join(field_names) or 'none'})",
                            )

                    debug_response = await meta_client.get(
                        f"https://graph.facebook.com/{settings.whatsapp_api_version}/"
                        "debug_token",
                        params={"input_token": settings.whatsapp_access_token},
                    )
                    debug_response.raise_for_status()
                    debug_payload = debug_response.json()
                    token_data = (
                        debug_payload.get("data", {})
                        if isinstance(debug_payload, dict)
                        else {}
                    )
                    token_app_id = str(token_data.get("app_id", "unknown"))
                    show("INFO", f"WhatsApp access token App ID: {token_app_id}")
                    if token_app_id != settings.meta_app_id:
                        failures += 1
                        show(
                            "FAIL",
                            "WhatsApp access token belongs to a different Meta app",
                        )
            except httpx.HTTPStatusError as exc:
                failures += 1
                show(
                    "FAIL",
                    "Could not inspect Meta app webhook configuration; "
                    f"HTTP {exc.response.status_code}: {exc.response.text[:300]}",
                )
            except Exception as exc:
                failures += 1
                show(
                    "FAIL",
                    "Could not inspect Meta app webhook configuration: "
                    f"{type(exc).__name__}: {exc}",
                )
        else:
            show("WARN", "META_APP_ID or META_APP_SECRET is missing")

        if langsmith_enabled:
            try:
                langsmith_client = LangSmithClient(
                    api_url=settings.langsmith_endpoint,
                    api_key=settings.langsmith_api_key,
                    workspace_id=settings.langsmith_workspace_id or None,
                )

                def check_langsmith() -> None:
                    next(langsmith_client.list_projects(limit=1), None)

                await asyncio.to_thread(check_langsmith)
                show(" OK ", "LangSmith API key and endpoint")
            except Exception as exc:
                failures += 1
                show("FAIL", f"LangSmith API: {type(exc).__name__}: {exc}")

        try:
            bot = LangChainBot(settings, store)
            chain = await bot._get_chain()
            answer = await chain.ainvoke(
                {"history": [], "question": "Reply with exactly the word OK."}
            )
            if str(answer).strip():
                show(" OK ", "OpenAI API and LangChain returned a response")
                if langsmith_enabled:
                    await asyncio.to_thread(wait_for_all_tracers)
                    show(" OK ", "LangSmith trace queue flushed")
            else:
                raise RuntimeError("empty response")
        except Exception as exc:
            failures += 1
            show("FAIL", f"OpenAI/LangChain: {type(exc).__name__}: {exc}")
    finally:
        await whatsapp.close()
        store.close()

    print("=" * 52)
    if failures:
        show("FAIL", f"Diagnostics finished with {failures} failed check(s)")
        return 1
    show("PASS", "Credentials and both external APIs are working")
    show("NEXT", "Confirm the Meta app is Live, then send a new WhatsApp message")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
