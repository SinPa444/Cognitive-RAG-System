"""Native LangChain conversation memory.

This module deliberately does *not* implement an in-house deque, JSON log, or
semantic-memory heuristic. ``RunnableWithMessageHistory`` owns message lifecycle
and LangChain's ``SQLChatMessageHistory`` persists each isolated conversation.
The prompt's ``MessagesPlaceholder(n_messages=...)`` provides the context window.
"""

from __future__ import annotations

from typing import Any

from cognitive_rag.config import Settings
from cognitive_rag.exceptions import OptionalDependencyError
from cognitive_rag.utils import sha256_text, validate_identifier


class LangChainConversationMemory:
    """Factory around LangChain's persistent chat-message-history implementation."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)

    def session_key(self, *, user_id: str, collection_id: str, conversation_id: str) -> str:
        """Create a stable opaque key; raw tenant IDs are not written into history rows."""
        user_id = validate_identifier(user_id, "user_id")
        conversation_id = validate_identifier(conversation_id, "conversation_id")
        return sha256_text(f"{user_id}:{collection_id}:{conversation_id}")

    def get_session_history(self, session_id: str) -> Any:
        """Return LangChain's SQL-backed history for ``RunnableWithMessageHistory``."""
        try:
            from langchain_community.chat_message_histories import SQLChatMessageHistory
        except ImportError as exc:
            raise OptionalDependencyError(
                "Persistent LangChain memory requires langchain-community and sqlalchemy. "
                "Run: pip install '.[core]'"
            ) from exc

        # LangChain changed this keyword from connection_string to connection. Keep
        # the app compatible with both maintained integration releases.
        try:
            return SQLChatMessageHistory(
                session_id=session_id, connection=self.settings.history_db_url
            )
        except TypeError:
            return SQLChatMessageHistory(
                session_id=session_id, connection_string=self.settings.history_db_url
            )

    def wrap(self, runnable: Any) -> Any:
        """Attach first-party LangChain history management to a runnable chain."""
        try:
            from langchain_core.runnables.history import RunnableWithMessageHistory
        except ImportError as exc:
            raise OptionalDependencyError("LangChain Core is required for chat memory.") from exc
        return RunnableWithMessageHistory(
            runnable,
            self.get_session_history,
            input_messages_key="question",
            history_messages_key="history",
        )

    def list_messages(
        self, *, user_id: str, collection_id: str, conversation_id: str
    ) -> list[dict[str, str]]:
        history = self.get_session_history(
            self.session_key(
                user_id=user_id,
                collection_id=collection_id,
                conversation_id=conversation_id,
            )
        )
        result: list[dict[str, str]] = []
        for message in history.messages:
            content = message.content
            if not isinstance(content, str):
                content = str(content)
            result.append({"role": getattr(message, "type", "unknown"), "content": content})
        return result

    def clear(self, *, user_id: str, collection_id: str, conversation_id: str) -> None:
        history = self.get_session_history(
            self.session_key(
                user_id=user_id,
                collection_id=collection_id,
                conversation_id=conversation_id,
            )
        )
        history.clear()
