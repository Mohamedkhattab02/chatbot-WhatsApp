import hashlib
import hmac

from app.whatsapp import extract_messages, split_whatsapp_text, verify_meta_signature


def test_verify_meta_signature() -> None:
    body = b'{"hello":"world"}'
    secret = "app-secret"
    signature = "sha256=" + hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()

    assert verify_meta_signature(body, signature, secret)
    assert not verify_meta_signature(body + b"!", signature, secret)
    assert not verify_meta_signature(body, None, secret)


def test_extract_text_messages_and_ignore_statuses() -> None:
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "12345"},
                            "messages": [
                                {
                                    "from": "972501234567",
                                    "id": "wamid.abc",
                                    "type": "text",
                                    "text": {"body": "שלום"},
                                }
                            ],
                            "statuses": [{"id": "outgoing-id", "status": "read"}],
                        },
                    }
                ]
            }
        ],
    }

    messages = extract_messages(payload)
    assert len(messages) == 1
    assert messages[0].sender == "972501234567"
    assert messages[0].text == "שלום"
    assert messages[0].phone_number_id == "12345"


def test_split_long_message() -> None:
    result = split_whatsapp_text("word " * 2_000, max_length=100)
    assert len(result) > 1
    assert all(len(chunk) <= 100 for chunk in result)
    assert " ".join(result).replace("  ", " ").strip() == ("word " * 2_000).strip()

