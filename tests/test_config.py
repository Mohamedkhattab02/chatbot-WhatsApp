import os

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


def test_langsmith_configuration_is_exported(monkeypatch) -> None:
    for name in (
        "LANGSMITH_TRACING",
        "LANGSMITH_API_KEY",
        "LANGSMITH_ENDPOINT",
        "LANGSMITH_PROJECT",
        "LANGSMITH_WORKSPACE_ID",
        "LANGSMITH_HIDE_INPUTS",
        "LANGSMITH_HIDE_OUTPUTS",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(
        _env_file=None,
        langsmith_tracing=True,
        langsmith_api_key="test-langsmith-key",
        langsmith_endpoint="https://example.langsmith.test",
        langsmith_project="whatsapp-test",
        langsmith_workspace_id="workspace-test",
    )

    assert settings.configure_langsmith_environment()
    assert os.environ["LANGSMITH_TRACING"] == "true"
    assert os.environ["LANGSMITH_API_KEY"] == "test-langsmith-key"
    assert os.environ["LANGSMITH_ENDPOINT"] == "https://example.langsmith.test"
    assert os.environ["LANGSMITH_PROJECT"] == "whatsapp-test"
    assert os.environ["LANGSMITH_WORKSPACE_ID"] == "workspace-test"
    assert os.environ["LANGSMITH_HIDE_INPUTS"] == "true"
    assert os.environ["LANGSMITH_HIDE_OUTPUTS"] == "true"


def test_langsmith_key_is_required_only_when_tracing_is_enabled() -> None:
    disabled = Settings(_env_file=None, langsmith_tracing=False)
    enabled = Settings(_env_file=None, langsmith_tracing=True, langsmith_api_key="")

    assert "LANGSMITH_API_KEY" not in disabled.missing_configuration()
    assert "LANGSMITH_API_KEY" in enabled.missing_configuration()
