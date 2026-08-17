from app.config import Settings


def test_allowed_phone_numbers_are_normalized() -> None:
    settings = Settings(
        _env_file=None,
        allowed_phone_numbers="+972 50-111-2233, 15551234567",
    )

    assert settings.sender_is_allowed("972501112233")
    assert settings.sender_is_allowed("+1 (555) 123-4567")
    assert not settings.sender_is_allowed("972599999999")


def test_empty_allowlist_allows_everyone() -> None:
    settings = Settings(_env_file=None, allowed_phone_numbers="")
    assert settings.sender_is_allowed("123")


def test_example_placeholders_are_reported_as_missing() -> None:
    settings = Settings(
        _env_file=None,
        openai_api_key="sk-proj-REPLACE_ME",
        whatsapp_access_token="REPLACE_ME",
        whatsapp_phone_number_id="REPLACE_ME",
        whatsapp_verify_token="choose-a-long-random-string",
        meta_app_secret="REPLACE_ME",
    )

    assert settings.missing_configuration() == [
        "OPENAI_API_KEY",
        "WHATSAPP_ACCESS_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_VERIFY_TOKEN",
        "META_APP_SECRET",
    ]
