from __future__ import annotations

import asyncio
import sys

import httpx

from app.config import get_settings


def show(status: str, message: str) -> None:
    print(f"[{status}] {message}", flush=True)


async def run() -> int:
    settings = get_settings()
    required = {
        "META_APP_ID": settings.meta_app_id,
        "META_APP_SECRET": settings.meta_app_secret,
        "WHATSAPP_ACCESS_TOKEN": settings.whatsapp_access_token,
        "WHATSAPP_BUSINESS_ACCOUNT_ID": settings.whatsapp_business_account_id,
        "WHATSAPP_VERIFY_TOKEN": settings.whatsapp_verify_token,
        "WEBHOOK_PUBLIC_URL": settings.webhook_public_url,
    }
    missing = [name for name, value in required.items() if not value.strip()]
    if missing:
        show("FAIL", "Missing configuration: " + ", ".join(missing))
        return 1

    graph_base = f"https://graph.facebook.com/{settings.whatsapp_api_version}"
    app_token = f"{settings.meta_app_id}|{settings.meta_app_secret}"

    print("\nMeta WhatsApp webhook repair")
    print("=" * 58)
    show("INFO", f"App ID: {settings.meta_app_id}")
    show("INFO", f"WABA ID: {settings.whatsapp_business_account_id}")
    show("INFO", f"Callback: {settings.webhook_public_url}")
    show("INFO", "Webhook field: messages")

    try:
        async with httpx.AsyncClient(timeout=45) as client:
            app_response = await client.post(
                f"{graph_base}/{settings.meta_app_id}/subscriptions",
                headers={"Authorization": f"Bearer {app_token}"},
                data={
                    "object": "whatsapp_business_account",
                    "callback_url": settings.webhook_public_url,
                    "verify_token": settings.whatsapp_verify_token,
                    "fields": "messages",
                    "include_values": "true",
                },
            )
            app_response.raise_for_status()
            show(" OK ", "App webhook subscription updated with field messages")

            waba_response = await client.post(
                f"{graph_base}/{settings.whatsapp_business_account_id}/subscribed_apps",
                headers={
                    "Authorization": f"Bearer {settings.whatsapp_access_token}"
                },
            )
            waba_response.raise_for_status()
            show(" OK ", "Current Meta app subscribed to the WABA")

            verify_app = await client.get(
                f"{graph_base}/{settings.meta_app_id}/subscriptions",
                headers={"Authorization": f"Bearer {app_token}"},
            )
            verify_app.raise_for_status()
            app_payload = verify_app.json()
            subscriptions = (
                app_payload.get("data", [])
                if isinstance(app_payload, dict)
                else []
            )
            whatsapp_items = [
                item
                for item in subscriptions
                if isinstance(item, dict)
                and item.get("object") == "whatsapp_business_account"
            ]
            if not whatsapp_items:
                raise RuntimeError("App subscription verification returned no WABA object")
            field_names = {
                str(field.get("name"))
                for item in whatsapp_items
                for field in item.get("fields", [])
                if isinstance(field, dict) and field.get("name")
            }
            if "messages" not in field_names:
                raise RuntimeError("messages field is still missing after update")
            show(" OK ", "Verified app-level messages subscription")

            verify_waba = await client.get(
                f"{graph_base}/{settings.whatsapp_business_account_id}/subscribed_apps",
                headers={
                    "Authorization": f"Bearer {settings.whatsapp_access_token}"
                },
            )
            verify_waba.raise_for_status()
            waba_payload = verify_waba.json()
            waba_items = (
                waba_payload.get("data", [])
                if isinstance(waba_payload, dict)
                else []
            )
            app_ids = {
                str(item.get("whatsapp_business_api_data", {}).get("id"))
                for item in waba_items
                if isinstance(item, dict)
                and isinstance(item.get("whatsapp_business_api_data"), dict)
            }
            if settings.meta_app_id not in app_ids:
                raise RuntimeError("Current app is still absent from WABA subscriptions")
            show(" OK ", "Verified current App ID in WABA subscriptions")
    except httpx.HTTPStatusError as exc:
        show(
            "FAIL",
            f"Meta returned HTTP {exc.response.status_code}: {exc.response.text[:600]}",
        )
        return 1
    except Exception as exc:
        show("FAIL", f"{type(exc).__name__}: {exc}")
        return 1

    print("=" * 58)
    show("PASS", "Meta webhook and WABA subscriptions are repaired")
    show("NEXT", "The Meta app must also be Live/Published for real messages")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
