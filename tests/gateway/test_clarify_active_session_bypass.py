"""Regression tests for clarify replies while a gateway session is busy."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from gateway.config import Platform, PlatformConfig
from gateway.platforms.base import (
    BasePlatformAdapter,
    SendResult,
)
from gateway.platforms.event import MessageEvent, MessageType
from gateway.session import SessionSource, build_session_key


class _ClarifyBypassAdapter(BasePlatformAdapter):
    def __init__(self):
        super().__init__(PlatformConfig(enabled=True, token="test"), Platform.TELEGRAM)

    async def connect(self):
        return True

    async def disconnect(self):
        pass

    async def send(self, chat_id, content, reply_to=None, metadata=None):
        return SendResult(success=True, message_id="text")

    async def get_chat_info(self, chat_id):
        return {"id": chat_id, "type": "private"}


def _event(text="custom answer"):
    return MessageEvent(
        text=text,
        message_type=MessageType.TEXT,
        source=SessionSource(
            platform=Platform.TELEGRAM,
            chat_id="12345",
            chat_type="private",
            user_id="user1",
        ),
        message_id="msg1",
    )


def _clear_clarify_state():
    from approval import clarify_gateway as cm

    with cm._lock:
        cm._entries.clear()
        cm._session_index.clear()


@pytest.mark.asyncio
async def test_active_session_routes_typed_choice_clarify_reply_to_runner_not_busy_queue():
    """Typed text must resolve a pending choice clarify even while the agent is busy.

    Telegram button clarifies keep the adapter session active while the agent
    thread blocks on ``wait_for_response``.  If the adapter only bypasses for
    entries already marked ``awaiting_text``, typed replies to the visible
    multi-choice prompt are handled as busy follow-ups and the clarify wait is
    never resolved.
    """
    _clear_clarify_state()
    from approval import clarify_gateway as cm

    adapter = _ClarifyBypassAdapter()
    adapter._message_handler = AsyncMock(return_value="")
    adapter._busy_session_handler = AsyncMock(return_value=True)
    event = _event("None of those are valid options")
    session_key = build_session_key(
        event.source,
        group_sessions_per_user=adapter.config.extra.get("group_sessions_per_user", True),
        thread_sessions_per_user=adapter.config.extra.get("thread_sessions_per_user", False),
    )
    adapter._active_sessions[session_key] = asyncio.Event()
    cm.register("clarify-1", session_key, "Pick one", ["A", "B"])

    await adapter.handle_message(event)

    adapter._message_handler.assert_awaited_once_with(event)
    adapter._busy_session_handler.assert_not_awaited()
    assert adapter._pending_messages == {}


@pytest.fixture
def pending_reply():
    from approval import clarify_gateway as cm
    from gateway.run import GatewayRunner

    adapter = _ClarifyBypassAdapter()
    adapter.resume_typing_for_chat = MagicMock()
    runner = GatewayRunner.__new__(GatewayRunner)
    runner._scale_to_zero_note_real_inbound = lambda: None
    runner._is_user_authorized_for_source = lambda source, **kwargs: True
    runner._session_key_for_source = build_session_key
    runner._delivery_adapter_for = lambda source: adapter
    session = build_session_key(_event().source)
    cm.clear_session(session)  # The adapter-only bypass test leaves its synthetic prompt pending.
    with patch("hermes_cli.plugins.invoke_hook", return_value=[]):
        yield runner, adapter, session
    cm.clear_session(session)


@pytest.mark.asyncio
@pytest.mark.parametrize("reply_text", ["请用这个附件继续处理", ""])
async def test_gateway_clarify_reply_preserves_document_path(pending_reply, reply_text):
    from approval import clarify_gateway as cm
    from tools.clarify_tool import clarify_tool

    runner, adapter, session = pending_reply
    event = _event(reply_text)
    event.message_type = MessageType.DOCUMENT
    event.media_urls = ["/host/cache/documents/doc_123_scope.pdf"]
    event.media_types = ["application/pdf"]
    event.media_filenames = ["情况说明.pdf"]
    agent_path = "/root/.hermes/cache/documents/doc_123_scope.pdf"
    entry = cm.register("clarify-document", session, "请发送文件", None)
    with patch("terminal_backends.credential_files.to_agent_visible_cache_path", return_value=agent_path) as mapper:
        assert await runner._handle_message(event) == ""
    answer = cm.wait_for_response(entry.clarify_id, timeout=0.1)
    assert isinstance(answer, cm.ClarifyResponsePayload)
    assert answer.user_response == reply_text
    mapper.assert_called_once_with(event.media_urls[0], host_spill=True)
    adapter.resume_typing_for_chat.assert_called_once_with(event.source.chat_id)
    result = json.loads(clarify_tool(
        [{"question": entry.question}, {"question": "Next?"}],
        callback=lambda qs: {"answers": {"q0": answer, "q1": "ok"}, "outcome": "submitted"},
    ))
    row, other = result["responses"]
    assert agent_path in row["response_context"] and "情况说明.pdf" in row["response_context"]
    assert "/host/" not in row["response_context"]
    assert row["user_response"] == (reply_text or None)
    assert "response_context" not in other


@pytest.mark.asyncio
async def test_gateway_clarify_choice_with_document_keeps_canonical_choice(pending_reply):
    from approval import clarify_gateway as cm

    runner, _, session = pending_reply
    event = _event("2")
    event.message_type = MessageType.DOCUMENT
    event.media_urls = ["/host/cache/documents/doc_456_scope.pdf"]
    event.media_types = ["application/pdf"]
    agent_path = "/root/.hermes/cache/documents/doc_456_scope.pdf"
    entry = cm.register("clarify-choice", session, "请选择处理方式", ["只查看", "继续处理"])
    with patch("terminal_backends.credential_files.to_agent_visible_cache_path", return_value=agent_path):
        assert await runner._handle_message(event) == ""
    answer = cm.wait_for_response(entry.clarify_id, timeout=0.1)
    assert isinstance(answer, cm.ClarifyResponsePayload)
    assert answer.user_response == "继续处理"
    assert agent_path in answer.response_context


@pytest.mark.asyncio
async def test_gateway_empty_voice_transcript_keeps_clarify_pending(pending_reply):
    from approval import clarify_gateway as cm

    runner, adapter, session = pending_reply
    event = _event("")
    event.message_type = MessageType.VOICE
    event.media_urls = ["/host/cache/voice/clarify-empty.ogg"]
    event.media_types = ["audio/ogg"]
    entry = cm.register("clarify-voice", session, "请用语音回答", None)
    runner._pending_event_audio_paths = lambda event: event.media_urls
    runner._prepare_clarify_reply_text = AsyncMock(return_value="")
    assert await runner._handle_message(event) == ""
    assert cm.get_pending(entry.clarify_id) is entry
    adapter.resume_typing_for_chat.assert_not_called()


@pytest.mark.asyncio
async def test_attachment_cannot_follow_a_reused_id_into_another_session(pending_reply):
    from approval import clarify_gateway as cm

    runner, _, session = pending_reply
    event = _event("2")
    event.media_urls = ["/host/scope.pdf"]
    cm.register("shared-id", session, "First?", ["a", "b"])
    other = cm.register("shared-id", "other-session", "Other?", ["a", "b"])
    try:
        with patch("terminal_backends.credential_files.to_agent_visible_cache_path") as mapper:
            assert await runner._hm_clarify_reply(event, event.source, session) is None
        mapper.assert_not_called()
        assert cm.get_pending("shared-id") is other
    finally:
        cm.clear_session("other-session")


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["", "9", "/stop"])
async def test_attachment_does_not_choose_or_cancel_a_choice_prompt(pending_reply, text):
    from approval import clarify_gateway as cm

    runner, adapter, session = pending_reply
    event = _event(text)
    event.media_urls = ["/host/scope.pdf"]
    entry = cm.register("needs-choice", session, "Pick", ["a", "b"])
    with patch("terminal_backends.credential_files.to_agent_visible_cache_path", return_value=None):
        result = await runner._hm_clarify_reply(event, event.source, session)
    assert result == ("" if text == "9" else None)
    assert cm.get_pending(entry.clarify_id) is entry
    adapter.resume_typing_for_chat.assert_not_called()


@pytest.mark.asyncio
async def test_active_session_bypass_uses_profile_namespaced_key_under_multiplex():
    """Regression for issue #82975: under a named-profile multiplex, the
    adapter's clarify bypass lookup must use the SAME profile-namespaced
    session key that the runner registers pending clarifies under
    (SessionStore._generate_session_key() includes
    profile=self._resolve_profile_for_key(source)), not the legacy
    unnamespaced key. Otherwise the lookup misses, and a user's answer to
    a pending clarify is routed to the busy-session queue instead of
    resolving it -- the turn then hangs until the clarify's 3600s timeout."""
    _clear_clarify_state()
    from approval import clarify_gateway as cm

    adapter = _ClarifyBypassAdapter()
    adapter._message_handler = AsyncMock(return_value="")
    adapter._busy_session_handler = AsyncMock(return_value=True)
    event = _event("None of those are valid options")

    # A session_store configured for profile multiplexing, matching what
    # the runner's SessionStore._generate_session_key() actually produces.
    session_store = MagicMock()
    session_store._resolve_profile_for_key.return_value = "ops"
    adapter._session_store = session_store

    profile_namespaced_key = build_session_key(
        event.source,
        group_sessions_per_user=adapter.config.extra.get("group_sessions_per_user", True),
        thread_sessions_per_user=adapter.config.extra.get("thread_sessions_per_user", False),
        profile="ops",
    )
    # Sanity: the profile-namespaced key really is different from the
    # legacy unnamespaced one -- otherwise this test wouldn't distinguish
    # the fixed behavior from the bug.
    legacy_key = build_session_key(
        event.source,
        group_sessions_per_user=adapter.config.extra.get("group_sessions_per_user", True),
        thread_sessions_per_user=adapter.config.extra.get("thread_sessions_per_user", False),
    )
    assert profile_namespaced_key != legacy_key

    adapter._active_sessions[profile_namespaced_key] = asyncio.Event()
    # The runner registers the pending clarify under its own
    # profile-namespaced key, exactly as it would in a real multiplexed
    # deployment.
    cm.register("clarify-1", profile_namespaced_key, "Pick one", ["A", "B"])

    await adapter.handle_message(event)

    adapter._message_handler.assert_awaited_once_with(event)
    adapter._busy_session_handler.assert_not_awaited()
    assert adapter._pending_messages == {}


