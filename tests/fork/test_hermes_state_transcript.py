"""Keep transcript behavior while retiring the old Fork-only reader switches."""

import pytest

from persistence.conversation.messages import ConversationRequest
from tests.fixtures.storage_read import conversation
from tests.fixtures.storage_seed import seed_messages, seed_session
from tests.gateway.fixtures.storage_handles import close_storage_handles as close_storage_handles, storage_handle


@pytest.fixture
def db(tmp_path):
    return storage_handle(tmp_path)


def test_get_messages_as_conversation_preserves_original_timestamps(db):
    seed_session(db, session_id="s_timestamp", source="cli")
    seed_messages(db, "s_timestamp", dict(role="user", content="hello", timestamp=1710000000.0))
    seed_messages(db, "s_timestamp", dict(role="assistant", content="world", timestamp=1710000001.0))

    messages = conversation(db, "s_timestamp")

    assert [(m["role"], m["content"], m["timestamp"]) for m in messages] == [
        ("user", "hello", 1710000000.0),
        ("assistant", "world", 1710000001.0),
    ]
    assert all(m["_db_persisted"] is True for m in messages)


def test_get_messages_as_conversation_keeps_insert_order_for_nonmonotonic_timestamps(db):
    seed_session(db, session_id="s_order_id", source="discord")
    seed_messages(db, "s_order_id", dict(role="user", content="first inserted", timestamp=200.0))
    seed_messages(db, "s_order_id", dict(role="assistant", content="first response", timestamp=201.0))
    seed_messages(db, "s_order_id", dict(role="user", content="late inserted but old event ts", timestamp=100.0))
    seed_messages(db, "s_order_id", dict(role="assistant", content="late response", timestamp=101.0))

    messages = conversation(db, "s_order_id")

    assert [m["content"] for m in messages] == [
        "first inserted",
        "first response",
        "late inserted but old event ts",
        "late response",
    ]


def test_get_messages_as_conversation_keeps_tool_pair_order(db):
    seed_session(db, session_id="s_tools", source="cli")
    seed_messages(db, "s_tools", dict(role="user", content="check", timestamp=200.0))
    seed_messages(db, "s_tools", dict(role="assistant", content="", timestamp=100.0,
        tool_calls=[{
            "id": "call_order", "type": "function",
            "function": {"name": "probe", "arguments": "{}"},
        }]))
    seed_messages(db, "s_tools", dict(role="tool", content="result", timestamp=50.0,
        tool_call_id="call_order", tool_name="probe"))
    seed_messages(db, "s_tools", dict(role="assistant", content="done", timestamp=150.0))

    messages = conversation(db, "s_tools")

    assert [m["role"] for m in messages] == ["user", "assistant", "tool", "assistant"]
    assert messages[1]["tool_calls"][0]["id"] == messages[2]["tool_call_id"]


@pytest.mark.parametrize(
    "legacy_kwargs",
    [{"include_timestamps": False}, {"order_by": "timestamp"}],
    ids=["timestamp_switch", "sort_switch"],
)
def test_get_messages_as_conversation_rejects_retired_switches(db, legacy_kwargs):
    seed_session(db, session_id="s_retired", source="cli")

    with pytest.raises(TypeError, match="unexpected keyword argument"):
        ConversationRequest(**legacy_kwargs)
