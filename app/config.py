from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_SYSTEM_PROMPT = (
    "אתה עוזר אישי מועיל, מדויק ונעים. "
    "ענה תמיד בשפה שבה המשתמש כתב. "
    "אם אינך יודע, אמור זאת בכנות ואל תמציא מידע."
)


class Settings(BaseSettings):
    """Configuration loaded from environment variables and a local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    log_level: str = "INFO"
    log_message_content: bool = False
    contact_email: str = ""

    openai_api_key: str = ""
    openai_model: str = "gpt-5.4-mini"
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    max_history_messages: int = Field(default=20, ge=0, le=100)
    max_stored_messages_per_user: int = Field(default=200, ge=2, le=10_000)

    langsmith_tracing: bool = False
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    langsmith_api_key: str = ""
    langsmith_project: str = "whatsapp-langchain-bot"
    langsmith_workspace_id: str = ""
    langsmith_hide_inputs: bool = True
    langsmith_hide_outputs: bool = True

    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_api_version: str = "v23.0"
    meta_app_id: str = ""
    meta_app_secret: str = ""
    verify_webhook_signature: bool = True
    mark_messages_as_read: bool = True
    allowed_phone_numbers: str = ""
    webhook_public_url: str = ""

    reset_command: str = "/reset"
    reset_confirmation_message: str = "היסטוריית השיחה נמחקה. אפשר להתחיל מחדש."
    data_deletion_command: str = "/delete-data"
    data_deletion_confirmation_message: str = (
        "כל נתוני השיחה שלך נמחקו ממסד הנתונים של הבוט."
    )
    unsupported_message: str = (
        "כרגע אני יכול לקרוא הודעות טקסט בלבד. נא לשלוח את השאלה כטקסט."
    )
    error_message: str = "מצטער, לא הצלחתי לענות כרגע. אפשר לנסות שוב בעוד רגע."

    database_url: str = "sqlite:///./whatsapp_bot.db"

    @property
    def allowed_senders(self) -> set[str]:
        return {
            self.normalize_phone(number)
            for number in self.allowed_phone_numbers.split(",")
            if number.strip()
        }

    @staticmethod
    def normalize_phone(number: str) -> str:
        return "".join(character for character in number if character.isdigit())

    def sender_is_allowed(self, sender: str) -> bool:
        allowed = self.allowed_senders
        return not allowed or self.normalize_phone(sender) in allowed

    def configure_langsmith_environment(self) -> bool:
        """Expose .env-backed tracing settings to the LangChain/LangSmith SDKs."""
        if not self.langsmith_tracing or not self.langsmith_api_key.strip():
            return False

        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_API_KEY"] = self.langsmith_api_key.strip()
        os.environ["LANGSMITH_ENDPOINT"] = self.langsmith_endpoint.strip()
        os.environ["LANGSMITH_PROJECT"] = self.langsmith_project.strip()
        os.environ["LANGSMITH_HIDE_INPUTS"] = (
            "true" if self.langsmith_hide_inputs else "false"
        )
        os.environ["LANGSMITH_HIDE_OUTPUTS"] = (
            "true" if self.langsmith_hide_outputs else "false"
        )
        if self.langsmith_workspace_id.strip():
            os.environ["LANGSMITH_WORKSPACE_ID"] = (
                self.langsmith_workspace_id.strip()
            )
        return True

    def missing_configuration(self) -> list[str]:
        values = {
            "OPENAI_API_KEY": self.openai_api_key,
            "WHATSAPP_ACCESS_TOKEN": self.whatsapp_access_token,
            "WHATSAPP_PHONE_NUMBER_ID": self.whatsapp_phone_number_id,
            "WHATSAPP_VERIFY_TOKEN": self.whatsapp_verify_token,
        }
        if self.verify_webhook_signature:
            values["META_APP_SECRET"] = self.meta_app_secret
        if self.langsmith_tracing:
            values["LANGSMITH_API_KEY"] = self.langsmith_api_key
        return [
            name
            for name, value in values.items()
            if (
                not value.strip()
                or "replace_me" in value.strip().casefold()
                or value.strip().casefold() == "choose-a-long-random-string"
            )
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
