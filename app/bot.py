from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

import httpx
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI

from app.config import Settings
from app.storage import ConversationStore
from app.whatsapp import IncomingMessage, WhatsAppClient


logger = logging.getLogger(__name__)


class LangChainBot:
    def __init__(self, settings: Settings, store: ConversationStore) -> None:
        self.settings = settings
        self.store = store
        self.chain = None
        self._chain_lock = asyncio.Lock()
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def _get_chain(self):
        """Build the API client only when the first real message is processed."""
        if self.chain is not None:
            return self.chain
        async with self._chain_lock:
            if self.chain is not None:
                return self.chain
            if not self.settings.openai_api_key.strip():
                raise RuntimeError("OPENAI_API_KEY is not configured")
            logger.info(
                "Initializing LangChain ChatOpenAI model=%s",
                self.settings.openai_model,
            )
            model = ChatOpenAI(
                model=self.settings.openai_model,
                api_key=self.settings.openai_api_key,
                timeout=60,
                max_retries=2,
            )
            prompt = ChatPromptTemplate.from_messages(
                [
                    ("system", self.settings.system_prompt),
                    MessagesPlaceholder(variable_name="history"),
                    ("human", "{question}"),
                ]
            )
            self.chain = prompt | model | StrOutputParser()
            logger.info("LangChain model initialization: OK")
            return self.chain

    async def answer(self, sender: str, question: str) -> str:
        # Serialize turns from the same user so history cannot be reordered.
        async with self._locks[sender]:
            chain = await self._get_chain()
            stored_history = self.store.get_history(
                sender, self.settings.max_history_messages
            )
            logger.info(
                "Calling OpenAI; sender=%s history_messages=%d question_chars=%d",
                _masked_sender(sender),
                len(stored_history),
                len(question),
            )
            history = [
                HumanMessage(content=content)
                if role == "human"
                else AIMessage(content=content)
                for role, content in stored_history
            ]
            answer = await chain.ainvoke(
                {"history": history, "question": question},
                config={
                    "run_name": "whatsapp-answer",
                    "tags": ["whatsapp", f"environment:{self.settings.app_env}"],
                    "metadata": {
                        "channel": "whatsapp",
                        "environment": self.settings.app_env,
                    },
                },
            )
            answer = str(answer).strip()
            if not answer:
                raise RuntimeError("The language model returned an empty response")
            self.store.add_exchange(sender, question, answer)
            logger.info(
                "OpenAI answer ready; sender=%s answer_chars=%d",
                _masked_sender(sender),
                len(answer),
            )
            return answer


class MessageProcessor:
    def __init__(
        self,
        settings: Settings,
        store: ConversationStore,
        bot: LangChainBot,
        whatsapp: WhatsAppClient,
    ) -> None:
        self.settings = settings
        self.store = store
        self.bot = bot
        self.whatsapp = whatsapp

    async def process(self, message: IncomingMessage) -> None:
        logger.info(
            "Processing inbound WhatsApp message; id=%s sender=%s type=%s",
            message.message_id,
            _masked_sender(message.sender),
            message.message_type,
        )
        if self.settings.log_message_content and message.text:
            logger.info("Inbound text (debug mode): %r", message.text[:500])

        if not self.settings.sender_is_allowed(message.sender):
            logger.warning(
                "Ignored message from sender outside allowlist: %s",
                _masked_sender(message.sender),
            )
            return

        if not self.store.claim_message(message.message_id, message.sender):
            logger.info("Ignored duplicate WhatsApp message: %s", message.message_id)
            return

        try:
            if self.settings.mark_messages_as_read:
                try:
                    await self.whatsapp.mark_as_read(message.message_id)
                    logger.info("Marked inbound WhatsApp message as read")
                except httpx.HTTPError:
                    logger.warning("Could not mark WhatsApp message as read", exc_info=True)

            response_text = await self._create_response(message)
            await self.whatsapp.send_text(
                recipient=message.sender,
                text=response_text,
                reply_to_message_id=message.message_id,
            )
            logger.info(
                "Message processing complete; reply sent to %s",
                _masked_sender(message.sender),
            )
        except Exception:
            self.store.release_message(message.message_id)
            logger.exception("Failed processing WhatsApp message %s", message.message_id)

    async def _create_response(self, message: IncomingMessage) -> str:
        if message.message_type != "text" or not message.text:
            logger.info("Returning unsupported-message reply")
            return self.settings.unsupported_message

        question = message.text.strip()
        if question.casefold() == self.settings.reset_command.strip().casefold():
            self.store.clear_history(message.sender)
            logger.info("Conversation history reset for %s", _masked_sender(message.sender))
            return self.settings.reset_confirmation_message

        if question.casefold() == self.settings.data_deletion_command.strip().casefold():
            self.store.clear_user_data(message.sender)
            logger.info("All user data deleted for %s", _masked_sender(message.sender))
            return self.settings.data_deletion_confirmation_message

        try:
            return await self.bot.answer(message.sender, question)
        except Exception:
            logger.exception("OpenAI/LangChain failed to produce an answer")
            return self.settings.error_message


def _masked_sender(sender: str) -> str:
    if len(sender) <= 4:
        return "****"
    return f"***{sender[-4:]}"
