"""Telegram send() must wait for reconnect instead of dropping the final reply.

A network blip can disconnect Telegram while the agent is sending its final
response. send() used to return "Not connected" immediately (retryable=False),
so the delivery ledger held the answer until the next gateway boot — hours
later. QQBot already waits; these tests pin the same contract on Telegram,
including the reconnect-watcher case that *replaces* the adapter object.
"""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import SendResult
from plugins.platforms.telegram.adapter import TelegramAdapter


def _make_adapter() -> TelegramAdapter:
    adapter = TelegramAdapter(PlatformConfig(enabled=True, token="test-token"))
    adapter._rich_send_disabled = True
    adapter.send_typing = AsyncMock()
    adapter._RECONNECT_WAIT_SECONDS = 0.6
    adapter._RECONNECT_POLL_INTERVAL = 0.05
    return adapter


def _connected_bot() -> MagicMock:
    bot = MagicMock()
    bot.send_message = AsyncMock(return_value=MagicMock(message_id=42))
    return bot


@pytest.mark.asyncio
async def test_send_waits_and_succeeds_when_bot_returns():
    adapter = _make_adapter()
    adapter._bot = None

    async def restore_bot() -> None:
        await asyncio.sleep(0.12)
        adapter._bot = _connected_bot()

    asyncio.get_running_loop().create_task(restore_bot())
    result = await adapter.send("123", "hello")

    assert result.success is True
    assert result.message_id == "42"
    adapter._bot.send_message.assert_awaited()


@pytest.mark.asyncio
async def test_send_delegates_to_replacement_adapter_installed_mid_wait():
    old = _make_adapter()
    old._bot = None

    live = _make_adapter()
    live._bot = _connected_bot()
    live._RECONNECT_WAIT_SECONDS = 0.01

    runner = MagicMock()
    runner.adapters = {}
    runner._adapters_for_profile = lambda _profile: runner.adapters
    old.gateway_runner = runner

    async def install_replacement() -> None:
        await asyncio.sleep(0.12)
        runner.adapters[old.platform] = live

    asyncio.get_running_loop().create_task(install_replacement())
    result = await old.send("123", "hello")

    assert result.success is True
    assert result.message_id == "42"
    live._bot.send_message.assert_awaited()


@pytest.mark.asyncio
async def test_send_delegates_immediately_when_replacement_already_live():
    old = _make_adapter()
    old._bot = None
    live = _make_adapter()
    live._bot = _connected_bot()
    runner = MagicMock()
    runner.adapters = {old.platform: live}
    runner._adapters_for_profile = lambda _profile: runner.adapters
    old.gateway_runner = runner
    old._wait_for_reconnection = AsyncMock(
        side_effect=AssertionError("must not wait when replacement is already live")
    )

    result = await old.send("123", "hello")

    assert result.success is True
    live._bot.send_message.assert_awaited()


@pytest.mark.asyncio
async def test_send_timeout_is_retryable_not_connected():
    adapter = _make_adapter()
    adapter._bot = None
    adapter._RECONNECT_WAIT_SECONDS = 0.15
    adapter._RECONNECT_POLL_INTERVAL = 0.05

    result = await adapter.send("123", "hello")

    assert result.success is False
    assert result.error == "Not connected"
    assert result.retryable is True


@pytest.mark.asyncio
async def test_send_permanent_fatal_fails_immediately_without_wait():
    adapter = _make_adapter()
    adapter._bot = None
    adapter._set_fatal_error("telegram_auth_error", "invalid token", retryable=False)
    adapter._wait_for_reconnection = AsyncMock(
        side_effect=AssertionError("must not wait on permanent fatal")
    )

    result = await adapter.send("123", "hello")

    assert result.success is False
    assert result.error == "Not connected"
    assert result.retryable is False


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["ready", "during-wait", "offline"])
async def test_document_reconnect_keeps_payload_and_metadata(tmp_path, state):
    from types import SimpleNamespace
    old, live = _make_adapter(), _make_adapter()
    old._bot = None
    old._RECONNECT_WAIT_SECONDS = 0.3 if state == "during-wait" else 0.03
    old._RECONNECT_POLL_INTERVAL = 0.005
    live._bot = _connected_bot()
    uploads = []

    async def upload(**kwargs):
        uploads.append({**kwargs, "payload": kwargs["document"].read()})
        return SimpleNamespace(message_id=43)

    live._bot.send_document = AsyncMock(side_effect=upload)
    runner = SimpleNamespace(adapters={old.platform: live} if state == "ready" else {})
    runner._adapters_for_profile = lambda profile: runner.adapters if profile is None else {}
    old.gateway_runner = runner
    artifact = tmp_path / "report.json"
    artifact.write_bytes(b"preserved attachment")

    async def reconnect():
        await asyncio.sleep(0.01)
        runner.adapters[old.platform] = live

    task = asyncio.create_task(reconnect()) if state == "during-wait" else None
    try:
        result = await old.send_document("123", str(artifact), caption="report", file_name="download.json",
                                         reply_to="7", metadata={"disable_notification": True})
    finally:
        if task is not None:
            await task
    assert result.success is (state != "offline")
    if state == "offline":
        assert result.retryable is True
        assert uploads == []
    else:
        assert len(uploads) == 1
        sent = uploads[0]
        assert sent["payload"] == b"preserved attachment"
        assert sent["filename"] == "download.json"
        assert sent["caption"] == "report"
        assert sent["chat_id"] == 123
        assert sent["reply_to_message_id"] == 7
        assert sent["disable_notification"] is True


@pytest.mark.asyncio
async def test_reset_after_the_request_was_written_is_never_resent():
    """A connection reset after sendMessage was written may already be in the chat (#64238)."""
    import httpx
    from telegram.error import NetworkError

    adapter = TelegramAdapter(PlatformConfig(enabled=True, token="test-token"))
    adapter._bot = MagicMock()
    lost = NetworkError("httpx.RemoteProtocolError: Server disconnected without sending a response.")
    lost.__cause__ = httpx.RemoteProtocolError("Server disconnected without sending a response.")
    adapter._bot.send_message = AsyncMock(side_effect=lost)
    adapter._bot.send_chat_action = AsyncMock()

    result = await adapter._send_with_retry("4242", "hello", max_retries=2, base_delay=0)

    assert result.success is False and result.retryable is False
    assert adapter._bot.send_message.await_count == 1  # no in-loop resend, no gateway retry, no plain fallback

    refused = NetworkError("httpx.ConnectError: All connection attempts failed")
    refused.__cause__ = httpx.ConnectError("All connection attempts failed")
    adapter._bot.send_message = AsyncMock(side_effect=[refused, MagicMock(message_id=9)])
    with patch("plugins.platforms.telegram.adapter.asyncio.sleep", AsyncMock()):
        assert (await adapter.send("4242", "hello")).success  # never left: retried and delivered


def _multiplexed_runner(primary_live, profile_maps):
    """The real ``GatewayRunner`` profile-scoped lookup: primary map + per-profile maps."""
    from gateway.run import GatewayRunner

    runner = object.__new__(GatewayRunner)
    runner.adapters = {primary_live.platform: primary_live}
    runner._profile_adapters = profile_maps
    return runner


def _retired_secondary(profile: str = "yori") -> TelegramAdapter:
    old = _make_adapter()
    old._bot = None
    old.set_owner_profile(profile)
    return old


@pytest.mark.asyncio
async def test_retired_secondary_never_sends_through_the_primary_bot():
    """#143364: a torn-down secondary with no live replacement fails closed instead of handing its
    in-flight progress to the primary profile's bot."""
    old = _retired_secondary()
    primary_live = _make_adapter()
    primary_live._bot = _connected_bot()
    old.gateway_runner = _multiplexed_runner(primary_live, {"yori": {}})

    result = await old.send("123", "progress")
    edited = await old.edit_message("123", "7", "progress")
    deleted = await old.delete_message("123", "7")

    assert (result.success, edited.success, deleted) == (False, False, False)
    primary_live._bot.send_message.assert_not_called()
    primary_live._bot.edit_message_text.assert_not_called()
    primary_live._bot.delete_message.assert_not_called()


@pytest.mark.asyncio
async def test_retired_adapter_edits_and_deletes_through_its_same_profile_replacement():
    """#98228: progress edits and cleanup deletes on a retired adapter reach the live replacement of
    its own profile, like ``send()`` already does, instead of failing as "Not connected"."""
    old = _retired_secondary()
    replacement = _make_adapter()
    replacement._bot = _connected_bot()
    replacement.set_owner_profile("yori")
    replacement.edit_message = AsyncMock(return_value=SendResult(success=True, message_id="7"))
    replacement.delete_message = AsyncMock(return_value=True)
    primary_live = _make_adapter()
    primary_live._bot = _connected_bot()
    old.gateway_runner = _multiplexed_runner(primary_live, {"yori": {old.platform: replacement}})

    edited = await old.edit_message("123", "7", "progress", finalize=True)
    deleted = await old.delete_message("123", "7")

    assert edited.success is True and edited.message_id == "7"
    assert deleted is True
    replacement.edit_message.assert_awaited_once_with("123", "7", "progress", finalize=True, metadata=None)
    replacement.delete_message.assert_awaited_once_with("123", "7")


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["ready", "during-wait", "same-adapter", "offline", "fatal"])
async def test_document_reconnect_keeps_payload_and_same_profile(tmp_path, state):
    old = _retired_secondary()
    old._RECONNECT_WAIT_SECONDS = 0.2 if state in {"during-wait", "same-adapter"} else 0.02
    old._RECONNECT_POLL_INTERVAL = 0.005
    live = old if state == "same-adapter" else _retired_secondary()
    primary = _make_adapter()
    primary_bot = _connected_bot()
    primary._bot = primary_bot
    primary_bot.send_document = AsyncMock()
    profiles = {"yori": {}}
    old.gateway_runner = _multiplexed_runner(primary, profiles)
    bot = _connected_bot()
    uploads = []

    async def upload(**kwargs):
        uploads.append({**kwargs, "payload": kwargs["document"].read()})
        return MagicMock(message_id=43)

    bot.send_document = AsyncMock(side_effect=upload)
    artifact = tmp_path / "report.json"
    artifact.write_bytes(b"preserved attachment")

    def reconnect():
        live._bot = bot
        profiles["yori"][old.platform] = live

    timer = None
    if state == "ready":
        reconnect()
        old._wait_for_reconnection = AsyncMock(side_effect=AssertionError("replacement is already live"))
    elif state in {"during-wait", "same-adapter"}:
        timer = asyncio.get_running_loop().call_later(0.01, reconnect)
    elif state == "fatal":
        old._set_fatal_error("telegram_auth_error", "invalid token", retryable=False)
        old._wait_for_reconnection = AsyncMock(side_effect=AssertionError("permanent fatal must not wait"))
    try:
        result = await old.send_document(
            "-100123", str(artifact), caption="report", file_name="download.json", reply_to="7",
            metadata={"thread_id": "17", "disable_notification": True})
    finally:
        if timer is not None:
            timer.cancel()
    primary_bot.send_document.assert_not_awaited()
    if state in {"offline", "fatal"}:
        assert not result.success
        assert result.error == "Not connected"
        assert result.retryable is (state == "offline")
        assert uploads == []
    else:
        assert result.success and result.message_id == "43"
        assert len(uploads) == 1
        sent = uploads[0]
        assert sent["payload"] == b"preserved attachment"
        assert sent["filename"] == "download.json"
        assert sent["caption"] == "report"
        assert sent["chat_id"] == -100123
        assert sent["message_thread_id"] == 17
        assert sent["reply_to_message_id"] == 7
        assert sent["disable_notification"] is True
