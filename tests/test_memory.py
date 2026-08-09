from pathlib import Path

from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from cognitive_rag.config import Settings
from cognitive_rag.history import LangChainConversationMemory


def test_runnable_with_message_history_uses_native_langchain_history(tmp_path: Path) -> None:
    memory = LangChainConversationMemory(Settings(data_dir=tmp_path / "data"))
    history = InMemoryChatMessageHistory()
    memory.get_session_history = lambda _: history  # type: ignore[method-assign]

    chain = memory.wrap(
        RunnableLambda(lambda payload: AIMessage(content=f"answer: {payload['question']}"))
    )
    key = memory.session_key(
        user_id="alice", collection_id="collection-1", conversation_id="session-1"
    )
    response = chain.invoke(
        {"question": "سلام", "context": ""},
        config={"configurable": {"session_id": key}},
    )

    assert response.content == "answer: سلام"
    assert [message.type for message in history.messages] == ["human", "ai"]
    assert history.messages[0].content == "سلام"
