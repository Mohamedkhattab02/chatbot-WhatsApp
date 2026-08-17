from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass
from typing import Any

import httpx


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class IncomingMessage:
    message_id: str
    sender: str
    message_type: str
    text: str | None
    phone_number_id: str | None = None


def verify_meta_signature(body: bytes, signature: str | None, app_secret: str) -> bool:
    if not signature or not signature.startswith("sha256=") or not app_secret:
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def extract_messages(payload: dict[str, Any]) -> list[IncomingMessage]:
    if payload.get("object") != "whatsapp_business_account":
        return []

    result: list[IncomingMessage] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            metadata = value.get("metadata", {})
            phone_number_id = metadata.get("phone_number_id")
            for message in value.get("messages", []):
                message_id = message.get("id")
                sender = message.get("from")
                message_type = message.get("type", "unknown")
                if not message_id or not sender:
                    continue
                text = None
                if message_type == "text":
                    text = message.get("text", {}).get("body")
                result.append(
                    IncomingMessage(
                        message_id=str(message_id),
                        sender=str(sender),
                        message_type=str(message_type),
                        text=text if isinstance(text, str) else None,
                        phone_number_id=(
                            str(phone_number_id) if phone_number_id else None
                        ),
                    )
                )
    return result


def split_whatsapp_text(text: str, max_length: int = 4000) -> list[str]:
    """Split long answers without breaking words when possible."""
    text = text.strip()
    if not text:
        return ["..."]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_length:
        split_at = remaining.rfind("\n", 0, max_length + 1)
        if split_at < max_length // 2:
            split_at = remaining.rfind(" ", 0, max_length + 1)
        if split_at <= 0:
            split_at = max_length
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


class WhatsAppClient:
    def __init__(
        self,
        access_token: str,
        phone_number_id: str,
        api_version: str,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.phone_number_id = phone_number_id
        self.graph_base_url = f"https://graph.facebook.com/{api_version}"
        self.base_url = f"{self.graph_base_url}/{phone_number_id}/messages"
        self._client = httpx.AsyncClient(
            timeout=timeout_seconds,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def mark_as_read(self, message_id: str) -> None:
        logger.info("Calling Meta API to mark message as read; id=%s", message_id)
        response = await self._client.post(
            self.base_url,
            json={
                "messaging_product": "whatsapp",
                "status": "read",
                "message_id": message_id,
            },
        )
        response.raise_for_status()
        logger.info("Meta accepted read status; http_status=%d", response.status_code)

    async def send_text(
        self,
        recipient: str,
        text: str,
        reply_to_message_id: str | None = None,
    ) -> None:
        chunks = split_whatsapp_text(text)
        logger.info(
            "Sending WhatsApp text reply; recipient=***%s chunks=%d total_chars=%d",
            recipient[-4:],
            len(chunks),
            len(text),
        )
        for index, chunk in enumerate(chunks):
            payload: dict[str, Any] = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": recipient,
                "type": "text",
                "text": {"preview_url": False, "body": chunk},
            }
            if index == 0 and reply_to_message_id:
                payload["context"] = {"message_id": reply_to_message_id}
            response = await self._client.post(self.base_url, json=payload)
            response.raise_for_status()
            response_data = response.json()
            sent_messages = response_data.get("messages", [])
            sent_id = sent_messages[0].get("id") if sent_messages else "unknown"
            logger.info(
                "Meta accepted reply chunk %d/%d; http_status=%d message_id=%s",
                index + 1,
                len(chunks),
                response.status_code,
                sent_id,
            )

    async def get_phone_status(self) -> dict[str, Any]:
        """Validate credentials and return non-secret phone metadata from Meta."""
        phone_url = self.base_url.rsplit("/messages", 1)[0]
        response = await self._client.get(
            phone_url,
            params={
                "fields": "id,display_phone_number,verified_name,quality_rating"
            },
        )
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    async def get_subscribed_apps(self, waba_id: str) -> list[dict[str, Any]]:
        """Return apps currently subscribed to webhook events for the WABA."""
        response = await self._client.get(
            f"{self.graph_base_url}/{waba_id}/subscribed_apps"
        )
        response.raise_for_status()
        data = response.json()
        apps = data.get("data", []) if isinstance(data, dict) else []
        return [item for item in apps if isinstance(item, dict)]
