from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text, create_engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender: Mapped[str] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class ProcessedMessage(Base):
    __tablename__ = "processed_messages"

    message_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    sender: Mapped[str] = mapped_column(String(64), index=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


def _normalize_database_url(url: str) -> str:
    # Render and some providers still expose postgres:// URLs.
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


class ConversationStore:
    def __init__(self, database_url: str, max_stored_messages: int = 200) -> None:
        normalized_url = _normalize_database_url(database_url)
        connect_args = (
            {"check_same_thread": False}
            if normalized_url.startswith("sqlite")
            else {}
        )
        self.engine = create_engine(
            normalized_url,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
        self.session_factory = sessionmaker(
            bind=self.engine, expire_on_commit=False, class_=Session
        )
        self.max_stored_messages = max_stored_messages

    def initialize(self) -> None:
        Base.metadata.create_all(self.engine)

    def close(self) -> None:
        self.engine.dispose()

    def claim_message(self, message_id: str, sender: str) -> bool:
        """Atomically claim an inbound message, preventing duplicate replies."""
        with self.session_factory() as session:
            try:
                session.add(ProcessedMessage(message_id=message_id, sender=sender))
                session.commit()
                return True
            except IntegrityError:
                session.rollback()
                return False

    def release_message(self, message_id: str) -> None:
        with self.session_factory() as session:
            session.execute(
                delete(ProcessedMessage).where(
                    ProcessedMessage.message_id == message_id
                )
            )
            session.commit()

    def get_history(self, sender: str, limit: int) -> list[tuple[str, str]]:
        if limit <= 0:
            return []
        with self.session_factory() as session:
            rows = list(
                session.execute(
                    select(ChatMessage)
                    .where(ChatMessage.sender == sender)
                    .order_by(ChatMessage.id.desc())
                    .limit(limit)
                ).scalars()
            )
        rows.reverse()
        return [(row.role, row.content) for row in rows]

    def add_exchange(self, sender: str, user_text: str, assistant_text: str) -> None:
        with self.session_factory() as session:
            session.add_all(
                [
                    ChatMessage(sender=sender, role="human", content=user_text),
                    ChatMessage(
                        sender=sender, role="assistant", content=assistant_text
                    ),
                ]
            )
            session.commit()

            stale_ids = list(
                session.execute(
                    select(ChatMessage.id)
                    .where(ChatMessage.sender == sender)
                    .order_by(ChatMessage.id.desc())
                    .offset(self.max_stored_messages)
                ).scalars()
            )
            if stale_ids:
                session.execute(
                    delete(ChatMessage).where(ChatMessage.id.in_(stale_ids))
                )
                session.commit()

    def clear_history(self, sender: str) -> None:
        with self.session_factory() as session:
            session.execute(delete(ChatMessage).where(ChatMessage.sender == sender))
            session.commit()

    def clear_user_data(self, sender: str) -> None:
        """Delete conversation content and inbound-message identifiers for a user."""
        with self.session_factory() as session:
            session.execute(delete(ChatMessage).where(ChatMessage.sender == sender))
            session.execute(
                delete(ProcessedMessage).where(ProcessedMessage.sender == sender)
            )
            session.commit()
