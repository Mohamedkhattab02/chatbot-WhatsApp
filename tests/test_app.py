import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        openai_api_key="test-openai-key",
        whatsapp_access_token="test-whatsapp-token",
        whatsapp_phone_number_id="123456",
        whatsapp_verify_token="verify-me",
        meta_app_secret="meta-secret",
        database_url=f"sqlite:///{tmp_path / 'app.db'}",
    )


def test_health_and_webhook_verification(tmp_path) -> None:
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        health = client.get("/health")
        verified = client.get(
            "/webhook/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "verify-me",
                "hub.challenge": "challenge-value",
            },
        )
        rejected = client.get(
            "/webhook/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "wrong",
                "hub.challenge": "challenge-value",
            },
        )

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert verified.status_code == 200
    assert verified.text == "challenge-value"
    assert rejected.status_code == 403


def test_status_webhook_is_accepted_without_triggering_a_message(tmp_path) -> None:
    settings = make_settings(tmp_path)
    app = create_app(settings)
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"changes": [{"value": {"statuses": []}}]}],
        },
        separators=(",", ":"),
    ).encode()
    signature = "sha256=" + hmac.new(
        settings.meta_app_secret.encode(), body, hashlib.sha256
    ).hexdigest()

    with TestClient(app) as client:
        response = client.post(
            "/webhook/whatsapp",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": signature,
            },
        )

    assert response.status_code == 200
    assert response.json() == {"status": "accepted", "messages": 0}


def test_webhook_rejects_invalid_signature(tmp_path) -> None:
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        response = client.post(
            "/webhook/whatsapp",
            json={"object": "whatsapp_business_account"},
            headers={"X-Hub-Signature-256": "sha256=invalid"},
        )

    assert response.status_code == 401
