"""Tests for gateway /compress user-facing messaging."""

import asyncio
import threading
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from gateway.config import GatewayConfig, Platform, PlatformConfig
from gateway.platforms.event import MessageEvent
from gateway.session import SessionEntry, SessionSource, build_session_key


def _make_source() -> SessionSource:
    return SessionSource(
        platform=Platform.TELEGRAM,
        user_id="u1",
        chat_id="c1",
        user_name="tester",
        chat_type="dm",
    )


def _make_event(text: str = "/compress") -> MessageEvent:
    return MessageEvent(text=text, source=_make_source(), message_id="m1")


def _make_history() -> list[dict[str, str]]:
    return [
        {"role": "user", "content": "one"},
        {"role": "assistant", "content": "two"},
        {"role": "user", "content": "three"},
        {"role": "assistant", "content": "four"},
    ]


def _make_runner(history: list[dict[str, str]]):
    from gateway.run import GatewayRunner

    runner = object.__new__(GatewayRunner)
    runner.config = GatewayConfig(
        platforms={Platform.TELEGRAM: PlatformConfig(enabled=True, token="***")}
    )
    session_entry = SessionEntry(
        session_key=build_session_key(_make_source()),
        session_id="sess-1",
        created_at=datetime.now(),
        updated_at=datetime.now(),
        platform=Platform.TELEGRAM,
        chat_type="dm",
    )
    runner.session_store = MagicMock()
    runner.session_store.get_or_create_session.return_value = session_entry
    runner.session_store.load_transcript.return_value = history
    runner.session_store.rewrite_transcript = MagicMock()
    runner.session_store.update_session = MagicMock()
    runner.session_store._save = MagicMock()
    runner._session_db = None
    return runner


@pytest.mark.asyncio
async def test_real_manual_builder_reuses_real_cached_parent_after_store_reload(tmp_path, monkeypatch):
    from copy import deepcopy
    from agent.compaction import conversation_compression_manual as manual
    from agent.context_compressor import ContextCompressor
    from gateway.run import GatewayRunner
    from hermes_cli import plugins
    from run_agent import AIAgent
    from fork_features.request_fork import FrozenRequest
    from fork_features.request_fork.manual import remember_manual_request
    from tests.fixtures.storage_read import transcript_rows
    from tests.fixtures.storage_seed import seed_messages

    def tool_defs(**kwargs):
        name = "memory" if kwargs.get("enabled_toolsets") == ["memory"] else "read_file"
        return [{"type": "function", "function": {
            "name": name, "description": "test tool", "parameters": {"type": "object", "properties": {}},
        }}]

    monkeypatch.setattr("model_tools.get_tool_definitions", tool_defs)
    monkeypatch.setattr("model_tools.check_toolset_requirements", dict)
    monkeypatch.setattr("agent.model_metadata._resolve_custom_endpoint_context_length", lambda *a, **kw: 128_000)
    runtime: dict = {"provider": "custom", "api_mode": "codex_responses", "api_key": "test",
               "base_url": "https://api.example.test/v1"}
    monkeypatch.setattr("gateway.run._resolve_runtime_agent_kwargs", lambda: dict(runtime))
    monkeypatch.setattr("gateway.run._resolve_gateway_model", lambda *a: "gpt-6.1-sol")
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    runner = GatewayRunner(GatewayConfig())
    entry = runner.session_store.get_or_create_session(_make_source())
    db = runner.session_store.persistence
    assert db is not None
    history = [{"role": role, "content": f"earlier exchange {i}: " + "long task history " * 200}
               for i in range(12) for role in ("user", "assistant")] + _make_history()
    history[-2]["content"] = "  three\n "
    history[-2]["api_content"] = history[-2]["content"] + "\nCURRENT RECALL"
    seed_messages(db, entry.session_id, *history)
    parent = AIAgent(**runtime, model="gpt-6.1-sol", session_id=entry.session_id,
                     persistence=db, platform="telegram", skip_memory=True,
                     skip_context_files=True, quiet_mode=True, enabled_toolsets=["file"])
    wire_rows = [{"role": "system", "content": "LIVE SYSTEM + REQUEST-ONLY CONTEXT"},
                 *deepcopy(history[:-1])]
    wire_rows[-1]["content"] = wire_rows[-1].pop("api_content")
    body = parent._build_api_kwargs(wire_rows)
    frozen = FrozenRequest(body=body, api_mode=parent.api_mode, fidelity="failed_wire",
                           captured_session_id=entry.session_id)
    remember_manual_request(parent, frozen, history[:-1])
    runner._agent_cache = {entry.session_key: (parent, "test-signature", 0.0)}
    runner._agent_cache_lock = threading.Lock()
    old = entry.session_id
    events = []
    summary_marker = "only the deterministic summarizer response"
    context_marker = "manual checkpoint for the continued task"
    manager = plugins.PluginManager()
    ctx = plugins.PluginContext(plugins.PluginManifest(name="manual-probe"), manager)
    real_compress = manual.compress_now

    def start(compression_id):
        events.append(("start", compression_id, ctx.request_fork.capture_current()))

    def summarize(*_args, **_kwargs):
        events.append(("summarize",))
        return summary_marker

    def prepare(compression_id):
        events.append(("prepare", compression_id))
        return {"source": "manual-probe", "context": context_marker}

    def finish(compression_id, outcome, session_id, old_session_id):
        rows = transcript_rows(db, session_id)
        events.append(("finish", compression_id, outcome, old_session_id, session_id,
                       runner.session_store.peek_session_id(entry.session_key), rows))

    ctx.register_hook("on_compression_start", start)
    ctx.register_hook("on_compression_prepare_commit", prepare)
    ctx.register_hook("on_compression_finish", finish)
    monkeypatch.setattr(plugins, "_delivery_manager", lambda: manager)
    monkeypatch.setattr(ContextCompressor, "_call_summary_llm", summarize)

    def inspect_checkpoint(tmp, messages, request, **kwargs):
        assert isinstance(tmp, AIAgent) and tmp is not parent
        assert (tmp.session_id, tmp.provider, tmp.base_url, tmp.model, tmp.api_mode) == (
            parent.session_id, parent.provider, parent.base_url, parent.model, parent.api_mode)
        assert [t["function"]["name"] for t in tmp.tools] == ["memory"]
        assert "read_file" in [t["function"]["name"] for t in getattr(parent, "tools", [])]
        snapshot = kwargs["request_fork"]
        assert snapshot is not None and snapshot.fidelity == "reused_out_of_turn"
        fork = snapshot.clone_body()
        assert fork["input"][:-1] == body["input"]
        assert "four" in str(fork["input"][-1])
        assert {k: v for k, v in fork.items() if k != "input"} == {
            k: v for k, v in body.items() if k != "input"}
        assert messages[-2]["content"] == history[-2]["content"].strip()
        assert messages[-2]["api_content"] == history[-2]["api_content"]
        events.append(("forward",))
        return real_compress(tmp, messages, request, **kwargs)

    monkeypatch.setattr(manual, "compress_now", inspect_checkpoint)
    try:
        result = await runner._handle_compress_command(_make_event())
        assert "Compressed:" in result, result
        assert [event[0] for event in events] == ["forward", "start", "summarize", "prepare", "finish"]
        _, attempt, captured = events[1]
        captured_request = captured._template.frozen_request
        assert captured_request.fidelity == "reused_out_of_turn"
        assert captured_request.clone_body()["input"][:-1] == body["input"]
        assert events[3] == ("prepare", attempt)
        _, finish_attempt, outcome, old_sid, sid, route, rows = events[-1]
        assert (finish_attempt, outcome, old_sid, route) == (attempt, "committed", old, sid)
        assert any(summary_marker in row["content"] for row in rows)
        assert any(context_marker in row["content"] and row["display_kind"] == "hidden" for row in rows)
        assert frozen.clone_body() == body
    finally:
        parent.close()
        runner.session_store.close_all_db_handles()


@pytest.mark.asyncio
async def test_compress_command_works_when_auto_compaction_disabled():
    """compression.enabled: false disables *automatic* compaction only.

    The gateway /compress handler has never gated on the flag — pin that
    contract (every manual-compress surface must allow manual compression
    regardless of the auto toggle, #64438) and the force=True cooldown
    bypass that manual compression relies on."""
    history = _make_history()
    compressed = [
        history[0],
        {"role": "assistant", "content": "compressed summary"},
        history[-1],
    ]
    runner = _make_runner(history)
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.compression_enabled = False
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (compressed, "")
    # Explicit non-lock-skip: MagicMock getattr would return a truthy mock.
    agent_instance._compression_skipped_due_to_lock = False

    def _estimate(messages, **_kwargs):
        return 100 if messages == history else 60

    with (
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "test-key"}),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance),
        patch("agent.model_metadata.estimate_request_tokens_rough", side_effect=_estimate),
    ):
        result = await runner._handle_compress_command(_make_event())

    assert "disabled" not in result.lower()
    assert "Compressed:" in result
    agent_instance._compress_context.assert_called_once()
    assert agent_instance._compress_context.call_args.kwargs.get("force") is True


@pytest.mark.asyncio
async def test_gateway_manual_compress_passes_full_request_fork_snapshot():
    from fork_features.request_fork import FrozenRequest

    history = _make_history()
    compressed = [
        history[0],
        {"role": "assistant", "content": "compressed summary"},
        history[-1],
    ]
    memory_only_tools = [
        {"type": "function", "function": {"name": "memory"}}
    ]
    tools = [
        {"type": "function", "function": {"name": "read_file"}},
        {"type": "function", "function": {"name": "long_task_state"}},
    ]
    runner = _make_runner(history)
    runner._session_db = MagicMock()
    runner._session_db.get_session = AsyncMock(
        return_value={"system_prompt": "PERSISTED LIVE SYSTEM"}
    )
    runner._session_db._db = MagicMock()
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance.tools = memory_only_tools
    agent_instance.api_mode = "codex_responses"
    agent_instance.is_subagent = False
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (compressed, "")
    agent_instance._compression_skipped_due_to_lock = False
    reconstructed = FrozenRequest(
        body={
            "model": "test-model",
            "instructions": "PERSISTED LIVE SYSTEM",
            "input": history,
            "tools": [
                {"type": "function", "name": "read_file", "parameters": {}},
                {
                    "type": "function",
                    "name": "long_task_state",
                    "parameters": {},
                },
            ],
        },
        fidelity="reconstructed_out_of_turn",
        captured_session_id="sess-1",
    )

    def _agent_factory(**kwargs):
        agent_instance.tools = (
            tools
            if kwargs.get("enabled_toolsets")
            == ["file", "long_task_continuity"]
            else memory_only_tools
        )
        return agent_instance

    with (
        patch(
            "gateway.run._resolve_runtime_agent_kwargs",
            return_value={"api_key": "test-key"},
        ),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("gateway.run._load_gateway_config", return_value={"agent": {}}),
        patch.object(
            runner,
            "_resolve_enabled_toolsets_for_source",
            return_value=["file", "long_task_continuity"],
        ),
        patch("run_agent.AIAgent", side_effect=_agent_factory),
        patch(
            "hermes_cli.lifecycle.has_hook",
            side_effect=lambda name: name == "on_compression_start",
        ),
        patch(
            "agent.model_metadata.estimate_request_tokens_rough",
            return_value=100,
        ),
        patch(
            "fork_features.request_fork.build_out_of_turn_compression_request_snapshot",
            return_value=reconstructed,
        ),
    ):
        await runner._handle_compress_command(_make_event())

    kwargs = agent_instance._compress_context.call_args.kwargs
    assert kwargs["request_fork"] is reconstructed
    assert kwargs["request_fork"].fidelity == "reconstructed_out_of_turn"


@pytest.mark.asyncio
async def test_manual_checkpoint_uses_cached_wire_prefix_without_changing_summary_agent():
    from copy import deepcopy
    from agent.transports.codex import ResponsesApiTransport
    from fork_features.request_fork import FrozenRequest
    from fork_features.request_fork.manual import remember_manual_request

    history = _make_history()
    runner = _make_runner(history)
    parent = SimpleNamespace(
        session_id="sess-1", api_mode="codex_responses", provider="custom",
        base_url="https://api.example.test/v1", model="test-model",
        _is_copilot_url=lambda: False, _is_codex_backend=lambda: False,
        _get_transport=lambda: ResponsesApiTransport(),
    )
    original = FrozenRequest(body={
        "model": "test-model", "instructions": "LIVE SYSTEM + GATEWAY CONTEXT",
        "input": [*deepcopy(history[:-2]),
                  {"role": "user", "content": "three\nCURRENT-TURN RECALL"}],
        "tools": [{"type": "function", "name": "read_file", "parameters": {}}],
        "prompt_cache_key": "actual-parent-key", "extra_headers": {"x-test": "preserved"},
    }, fidelity="failed_wire", captured_session_id="sess-1")
    remember_manual_request(parent, original, history[:-1])
    before = original.clone_body()
    tmp = MagicMock()
    tmp.session_id = "sess-1"
    tmp.api_mode = "codex_responses"
    tmp.provider = "custom"
    tmp.base_url = "https://api.example.test/v1"
    tmp.model = "test-model"
    tmp.is_subagent = False
    tmp._cached_system_prompt = "PERSISTED SYSTEM"
    tmp.tools = [{"type": "function", "function": {"name": "memory"}}]
    tmp._build_api_kwargs.side_effect = AssertionError("must not rebuild the checkpoint prefix")
    tmp.context_compressor.has_content_to_compress.return_value = True
    tmp._compression_skipped_due_to_lock = False
    tmp.context_compressor._last_compress_aborted = False
    tmp._compress_context.return_value = ([history[0], history[-1]], "")

    with (
        patch.object(runner, "_resolve_session_agent_runtime", return_value=("test-model", {"api_key": "test"})),
        patch.object(runner, "_cached_agent_for", return_value=parent),
        patch.object(runner, "_build_manual_compression_agent", AsyncMock(return_value=tmp)),
        patch("hermes_cli.lifecycle.has_hook", return_value=True),
        patch("agent.model_metadata.estimate_request_tokens_rough", return_value=100),
    ):
        result = await runner._handle_compress_command(_make_event())

    assert "Compressed:" in result
    kwargs = tmp._compress_context.call_args.kwargs
    fork = kwargs["request_fork"].clone_body()
    assert fork["instructions"] == before["instructions"]
    assert fork["tools"] == before["tools"]
    assert fork["prompt_cache_key"] == before["prompt_cache_key"]
    assert fork["extra_headers"] == before["extra_headers"]
    assert fork["input"][:len(before["input"])] == before["input"]
    assert "four" in str(fork["input"][len(before["input"]):])
    assert original.clone_body() == before
    assert tmp.tools[0]["function"]["name"] == "memory"
    assert tmp._cached_system_prompt == "PERSISTED SYSTEM"
    assert kwargs["force"] is True
    assert history[-2]["content"] == "three"  # recall stays request-only


@pytest.mark.asyncio
async def test_gateway_manual_compress_aborts_lifecycle_when_outer_persist_fails():
    history = _make_history()
    compressed = [
        history[0],
        {"role": "assistant", "content": "compressed summary"},
        history[-1],
    ]
    runner = _make_runner(history)
    runner.session_store.persist_rotated_compression_child = MagicMock(return_value=False)
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = "LIVE SYSTEM"
    agent_instance.tools = []
    agent_instance.api_mode = "codex_responses"
    agent_instance.is_subagent = False
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.session_id = "sess-rotated"
    agent_instance._last_compaction_in_place = False
    agent_instance._compress_context.return_value = (compressed, "")
    agent_instance._compression_skipped_due_to_lock = False
    finalized = []

    with (
        patch(
            "gateway.run._resolve_runtime_agent_kwargs",
            return_value={"api_key": "test-key"},
        ),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance),
        patch(
            "agent.conversation_compression."
            "finalize_context_engine_compression_notification",
            side_effect=lambda _agent, *, committed: finalized.append(committed),
        ),
        patch(
            "agent.model_metadata.estimate_request_tokens_rough",
            return_value=100,
        ),
    ):
        result = await runner._handle_compress_command(_make_event())

    assert "failed" in result.lower()
    assert finalized == [False]
    session_entry = runner.session_store.get_or_create_session.return_value
    assert session_entry.session_id == "sess-1"


@pytest.mark.asyncio
@pytest.mark.parametrize("warning_notifications", [True, False])
async def test_compress_command_surfaces_aux_model_failure_even_when_recovered(tmp_path, monkeypatch, warning_notifications):
    """When the user's configured ``auxiliary.compression.model`` errors out
    but compression recovers by retrying on the main model, /compress must
    STILL inform the user.  Silent recovery hides broken config the user
    needs to fix."""
    import gateway.run as gateway_run
    (tmp_path / "config.yaml").write_text(f"display: {{warning_notifications: {str(warning_notifications).lower()}}}")
    monkeypatch.setattr(gateway_run, "_hermes_home", tmp_path)
    history = _make_history()
    # Compressed transcript — normal successful compression, no placeholder.
    compressed = [
        history[0],
        {"role": "assistant", "content": "summary via main model"},
        history[-1],
    ]
    runner = _make_runner(history)
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    # Fallback placeholder was NOT used — recovery succeeded.
    agent_instance.context_compressor._last_compress_aborted = False
    agent_instance.context_compressor._last_summary_fallback_used = False
    agent_instance.context_compressor._last_summary_dropped_count = 0
    agent_instance.context_compressor._last_summary_error = None
    # But the configured aux model DID fail before the retry succeeded.
    agent_instance.context_compressor._last_aux_model_failure_model = (
        "gemini-3-flash-preview"
    )
    agent_instance.context_compressor._last_aux_model_failure_error = (
        "404 model not found: gemini-3-flash-preview"
    )
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (compressed, "")
    agent_instance._compression_skipped_due_to_lock = False

    def _estimate(messages, **_kwargs):
        if messages == history:
            return 100
        if messages == compressed:
            return 60
        raise AssertionError(f"unexpected transcript: {messages!r}")

    with (
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "***"}),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance),
        patch("agent.model_metadata.estimate_request_tokens_rough", side_effect=_estimate),
    ):
        result = await runner._handle_compress_command(_make_event())

    # Compression succeeded
    assert "Compressed:" in result
    # The broken aux model is surfaced to the user
    assert "gemini-3-flash-preview" in result
    assert "404" in result
    agent_instance.shutdown_memory_provider.assert_called_once()
    agent_instance.close.assert_called_once()


@pytest.mark.asyncio
async def test_compress_command_in_place_skips_destructive_rewrite():
    """In-place compaction (compression.in_place / #38763) persists via
    archive_and_compact() inside _compress_context — the previous active rows
    are soft-archived and the compacted set inserted. Calling
    rewrite_transcript() afterwards would invoke
    replace_messages(active_only=False), DELETEing the just-archived rows
    (silent data loss, #61145). The handler must skip the rewrite and still
    report success."""
    history = _make_history()
    compressed = [
        history[0],
        {"role": "assistant", "content": "compacted summary"},
        history[-1],
    ]
    runner = _make_runner(history)
    runner._session_db = object()
    session_entry = runner.session_store.get_or_create_session.return_value
    runner.session_store.rewrite_transcript = MagicMock()

    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    # In-place compaction: session_id is UNCHANGED but marked as a success.
    agent_instance._last_compaction_in_place = True
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (compressed, "")
    agent_instance._compression_skipped_due_to_lock = False

    def _estimate(messages, **_kwargs):
        if messages == history:
            return 100
        if messages == compressed:
            return 60
        raise AssertionError(f"unexpected transcript: {messages!r}")

    with (
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "***"}),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance),
        patch("agent.model_metadata.estimate_request_tokens_rough", side_effect=_estimate),
    ):
        result = await runner._handle_compress_command(_make_event())

    assert "Compressed:" in result
    # The destructive rewrite must NOT run — archive_and_compact() already
    # persisted, and rewrite_transcript would wipe the archived rows.
    runner.session_store.rewrite_transcript.assert_not_called()
    assert session_entry.session_id == "sess-1"
    agent_instance.shutdown_memory_provider.assert_called_once()
    agent_instance.close.assert_called_once()


@pytest.mark.asyncio
async def test_compress_command_preserves_platform_and_gateway_session_key():
    """The temporary compression agent must carry the originating source's
    platform and stable gateway session key, matching a normal gateway turn.
    Without them ``session_source_for`` falls back to a default "cli"
    host source, so an external context engine misattributes the retained
    transcript tail and later duplicates it on resume (#50422)."""
    history = _make_history()
    runner = _make_runner(history)
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (list(history), "")
    agent_instance._compression_skipped_due_to_lock = False

    with (
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "test-key"}),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance) as mock_agent,
        patch("agent.model_metadata.estimate_request_tokens_rough", return_value=100),
    ):
        await runner._handle_compress_command(_make_event())

    assert mock_agent.call_count == 1
    _, kwargs = mock_agent.call_args
    # Platform preserved as the live turn's config key (TELEGRAM -> "telegram"),
    # not the unbound "cli"/"local" fallback.
    assert kwargs.get("platform") == "telegram"
    # Stable gateway session key preserved, identical to a normal gateway turn.
    assert kwargs.get("gateway_session_key") == runner._session_key_for_source(_make_source())
    assert kwargs["gateway_session_key"]


@pytest.mark.asyncio
async def test_compress_command_agent_receives_configured_reasoning():
    """#85153 class: the throwaway /compress agent is an ``AIAgent()`` built from gateway config, so
    ``agent.reasoning_effort: none`` must reach it like a normal gateway turn — otherwise the transport
    applies its default effort (a 400 on non-reasoning models)."""
    history = _make_history()
    runner = _make_runner(history)
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (list(history), "")
    agent_instance._compression_skipped_due_to_lock = False

    with (
        patch("gateway.run._load_gateway_config", return_value={"agent": {"reasoning_effort": "none"}}),
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "test-key"}),
        patch("gateway.run._resolve_gateway_model", return_value="gpt-4o-mini"),
        patch("run_agent.AIAgent", return_value=agent_instance) as mock_agent,
        patch("agent.model_metadata.estimate_request_tokens_rough", return_value=100),
    ):
        await runner._handle_compress_command(_make_event())

    assert mock_agent.call_count == 1
    _, kwargs = mock_agent.call_args
    assert kwargs["reasoning_config"] == {"enabled": False}


@pytest.mark.asyncio
async def test_compress_command_passes_tool_messages_to_compressor():
    """Tool results must reach _compress_context (#3854).

    Filtering the transcript to user/assistant-only starved the
    compressor's tool-result pruning — tool messages are usually the bulk
    of the context.
    """
    history = [
        {"role": "user", "content": "run it"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "t1", "type": "function",
                            "function": {"name": "x", "arguments": "{}"}}],
        },
        {"role": "tool", "content": "BIG RESULT " * 50, "tool_call_id": "t1"},
        {"role": "assistant", "content": "done"},
        {"role": "user", "content": "thanks"},
        {"role": "assistant", "content": "np"},
    ]
    runner = _make_runner(history)
    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (list(history), "")

    with (
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "test-key"}),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance),
        patch("agent.model_metadata.estimate_request_tokens_rough", return_value=100),
    ):
        await runner._handle_compress_command(_make_event())

    args, _kwargs = agent_instance._compress_context.call_args
    passed = args[0]
    roles = [m.get("role") for m in passed]
    assert "tool" in roles, f"tool messages filtered out: {roles}"
    # Assistant tool_calls stubs (content=None) must survive too, or the
    # tool message would dangle without its call.
    assert any(m.get("tool_calls") for m in passed), "assistant tool_calls stub dropped"




@pytest.mark.asyncio
async def test_compress_command_multiplexed_runs_under_profile_secret_scope(tmp_path):
    """Manual /compress must install the source profile's secret scope.

    Multiplexed gateways resolve credentials fail-closed (Workstream A):
    ``get_secret`` raises ``UnscopedSecretError`` on any read outside a
    ``set_secret_scope`` block. The agent turn is scoped by ``_run_agent``'s
    wrapper, but slash-command dispatch is not — manual /compress reached the
    compressor's provider resolution unscoped and died with
    ``get_secret('OPENROUTER_BASE_URL') called with no profile secret scope
    active``. The credential read happens inside the executor hop, so this
    also pins that the handler uses the contextvar-preserving executor
    (``_run_in_executor_with_context``), not a bare ``run_in_executor``.
    """
    from agent import secret_scope as ss

    history = _make_history()
    compressed = [
        history[0],
        {"role": "assistant", "content": "compressed summary"},
        history[-1],
    ]
    runner = _make_runner(history)
    runner.config = GatewayConfig(
        platforms={Platform.TELEGRAM: PlatformConfig(enabled=True, token="***")},
        multiplex_profiles=True,
    )
    profile_home = tmp_path / "profiles" / "milo"
    profile_home.mkdir(parents=True)
    (profile_home / ".env").write_text(
        "OPENROUTER_BASE_URL=https://scoped.example/v1\n"
    )
    runner._resolve_profile_home_for_source = MagicMock(return_value=profile_home)

    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance.close = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.context_compressor._last_compress_aborted = False
    agent_instance.context_compressor._last_summary_fallback_used = False
    agent_instance.context_compressor._last_summary_dropped_count = 0
    agent_instance.context_compressor._last_summary_error = None
    agent_instance.context_compressor._last_aux_model_failure_model = None
    agent_instance.context_compressor._last_aux_model_failure_error = None
    agent_instance.session_id = "sess-1"
    agent_instance._compression_skipped_due_to_lock = False

    seen: dict[str, str | None] = {}

    def _compress(*_args, **_kwargs):
        # Runs in the executor thread — exactly where the aux client
        # resolves provider credentials. Fail-closed get_secret raises
        # here unless the profile scope survived the thread hop.
        seen["base_url"] = ss.get_secret("OPENROUTER_BASE_URL")
        return (compressed, "")

    agent_instance._compress_context.side_effect = _compress

    ss.set_multiplex_active(True)
    try:
        with (
            patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "***"}),
            patch("gateway.run._resolve_gateway_model", return_value="test-model"),
            patch("run_agent.AIAgent", return_value=agent_instance),
            patch("agent.model_metadata.estimate_request_tokens_rough", return_value=100),
        ):
            result = await runner._handle_compress_command(_make_event())
    finally:
        ss.set_multiplex_active(False)
        runner._shutdown_executor()

    assert "failed" not in result.lower(), result
    assert seen["base_url"] == "https://scoped.example/v1"
    runner._resolve_profile_home_for_source.assert_called_once()




@pytest.mark.asyncio
async def test_compress_command_cleanup_does_not_block_event_loop():
    """Manual /compress must not run agent teardown on the gateway event loop.

    #53175 offloaded session-expiry, hygiene, and shutdown cleanup, but the
    manual /compress finally still called ``_cleanup_agent_resources`` inline.
    A slow ``agent.close()`` there freezes the whole loop and stops the
    runtime-status heartbeat from advancing — the same wedge class as the
    original incident.

    Observation must happen from a side thread: if cleanup blocks the event
    loop, an ``await``-based waiter cannot sample ticks until close returns,
    which falsely looks healthy after the block ends.
    """
    import time

    history = _make_history()
    compressed = [
        history[0],
        {"role": "assistant", "content": "compressed summary"},
        history[-1],
    ]
    runner = _make_runner(history)

    release_close = threading.Event()

    agent_instance = MagicMock()
    agent_instance.shutdown_memory_provider = MagicMock()
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance.context_compressor._last_compress_aborted = False
    agent_instance.context_compressor._last_summary_fallback_used = False
    agent_instance.context_compressor._last_summary_dropped_count = 0
    agent_instance.context_compressor._last_summary_error = None
    agent_instance.context_compressor._last_aux_model_failure_model = None
    agent_instance.context_compressor._last_aux_model_failure_error = None
    agent_instance.session_id = "sess-1"
    agent_instance._compress_context.return_value = (compressed, "")
    agent_instance._compression_skipped_due_to_lock = False
    agent_instance._session_messages = None

    ticks = {"n": 0}
    stop = threading.Event()
    observed = {}

    async def _heartbeat():
        while not stop.is_set():
            ticks["n"] += 1
            await asyncio.sleep(0.005)

    def slow_close():
        observed["close_started"] = True
        baseline = ticks["n"]

        def _observer():
            # Start observation from the cleanup call itself. This excludes all
            # unrelated setup/import time before teardown begins.
            time.sleep(0.12)
            observed["ticks_during_block"] = ticks["n"] - baseline
            release_close.set()

        observer = threading.Thread(target=_observer, name="compress-cleanup-observer", daemon=True)
        observer.start()
        release_close.wait()
        observer.join()

    agent_instance.close = slow_close
    hb = asyncio.create_task(_heartbeat())

    with (
        patch.object(
            runner,
            "_resolve_session_agent_runtime",
            return_value=("test-model", {"api_key": "***"}),
        ),
        patch.object(
            runner,
            "_build_manual_compression_agent",
            AsyncMock(return_value=agent_instance),
        ),
        patch("agent.model_metadata.estimate_request_tokens_rough", return_value=100),
    ):
        result = await runner._handle_compress_command(_make_event())

    stop.set()
    await hb
    runner._shutdown_executor()

    assert "Compressed:" in result
    assert observed.get("close_started") is True
    assert observed.get("ticks_during_block", 0) >= 5, (
        "event loop was blocked during manual /compress cleanup: only "
        f"{observed.get('ticks_during_block')} ticks while agent.close() was running"
    )


@pytest.mark.parametrize("profile", ["main", "fitness"])
def test_rotated_compress_keeps_atomically_published_foreign_tail(tmp_path, monkeypatch, profile):
    """A rotated /compress must NOT rewrite the atomically-published child.

    publish_compression_child() writes handoff + cloned foreign tail in one transaction;
    the second rewrite_transcript(active_only=False) would DELETE the cloned tail (it is not
    in the in-memory handoff) and its failure surfaced as a false "failed to persist
    compressed transcript" even though the compression had already committed. The
    ``fitness`` row is a multiplexed named profile: its child is published in
    ``profiles/fitness/state.db`` before the routing index knows the child id.
    """
    from gateway.slash_commands_session import GatewaySessionCommandsMixin
    from gateway.session import AsyncSessionStore, SessionStore
    from persistence.conversation.lineage import CompressionChild
    from persistence.conversation.messages import NewMessage
    from tests.fixtures.storage_read import transcript_rows
    from tests.fixtures.storage_seed import seed_messages, seed_session

    root = tmp_path / "hermes"
    (root / "profiles" / "fitness").mkdir(parents=True)
    (root / "profiles" / "fitness" / "config.yaml").write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("HERMES_HOME", str(root))
    store = SessionStore(sessions_dir=root / "sessions", config=GatewayConfig(multiplex_profiles=True))
    parent, child = "parent", "child"
    entry = SessionEntry(
        session_key=f"agent:{profile}:discord:thread:123:123", session_id=parent,
        created_at=datetime.now(), updated_at=datetime.now(),
        platform=Platform.DISCORD, chat_type="thread",
    )
    store._entries[entry.session_key] = entry
    db = store._persistence_for_key(entry.session_key)
    seed_session(db, parent, "discord")
    seed_messages(db, parent, {"role": "assistant", "content": "old turn"})
    watermark = db.messages.active_watermark(parent).last_active
    seed_messages(db, parent, {"role": "assistant", "content": "concurrent foreign turn"})
    ceiling = db.messages.active_watermark(parent).last_active
    handoff = [{"role": "assistant", "content": "compressed summary"}]
    db.lineage.publish_compression_child(
        parent, CompressionChild(session_id=child, source="discord"),
        [NewMessage.from_live(m) for m in handoff], watermark=watermark, watermark_ceiling=ceiling,
        require_compression_lease=False,
    )

    def _destructive_rewrite(*_args, **_kwargs):
        raise AssertionError("published child must not be rewritten")
    store.rewrite_transcript = _destructive_rewrite

    runner = SimpleNamespace(
        async_session_store=AsyncSessionStore(store),
        _sync_telegram_topic_binding=MagicMock(),
    )
    agent = SimpleNamespace(session_id=child)
    try:
        asyncio.run(GatewaySessionCommandsMixin._persist_manual_compression(
            runner, agent, entry, _make_source(), handoff))
        assert entry.session_id == child
        assert [m["content"] for m in transcript_rows(db, child)] == [
            "compressed summary", "concurrent foreign turn",
        ]
    finally:
        store.close_all_db_handles()


def test_compaction_commit_after_a_resume_leaves_the_resumed_route_and_usage(tmp_path, monkeypatch):
    """A rotating /compress commits after a /resume took its key: the routing index (as reopened from
    disk) keeps the resumed session and its usage; the child is not adopted and nothing is reset."""
    from gateway.slash_commands_session import GatewaySessionCommandsMixin
    from gateway.session import AsyncSessionStore, SessionStore
    from tests.fixtures.storage_seed import seed_session

    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes"))
    sessions_dir = tmp_path / "hermes" / "sessions"
    store = SessionStore(sessions_dir=sessions_dir, config=GatewayConfig())
    key = "agent:main:telegram:dm:1:17585"
    db = store._persistence_for_key(key)
    for sid in ("parent", "newer", "child"):
        seed_session(db, sid, "telegram")
    store._entries[key] = SessionEntry(session_key=key, session_id="newer", created_at=datetime.now(),
                                       updated_at=datetime.now(), platform=Platform.TELEGRAM, chat_type="dm",
                                       last_prompt_tokens=43_210)  # the route /resume left
    store._save()
    compacting = SessionEntry(session_key=key, session_id="parent", created_at=datetime.now(),
                              updated_at=datetime.now(), platform=Platform.TELEGRAM, chat_type="dm")
    store.persist_rotated_compression_child = lambda *_a: True
    runner = SimpleNamespace(async_session_store=AsyncSessionStore(store), _sync_telegram_topic_binding=MagicMock())
    try:
        asyncio.run(GatewaySessionCommandsMixin._persist_manual_compression(
            runner, SimpleNamespace(session_id="child"), compacting, _make_source(), []))
        runner._sync_telegram_topic_binding.assert_not_called()
        asyncio.run(runner.async_session_store.update_session(key, last_prompt_tokens=0,
                                                              expected_session_id="parent"))
    finally:
        store.close_all_db_handles()
    reopened = SessionStore(sessions_dir=sessions_dir, config=GatewayConfig())
    try:
        entry = reopened.lookup_by_session_key(key)
        assert (entry.session_id, entry.last_prompt_tokens) == ("newer", 43_210)
    finally:
        reopened.close_all_db_handles()


@pytest.mark.asyncio
@pytest.mark.parametrize("trigger, expect_touch", [("cache_expiry", False), ("idle", False), (None, True)])
async def test_run_manual_compression_skips_session_store_activity_bump_for_background_triggers(
    trigger, expect_touch,
):
    """Regression for #166359: background cache_expiry / idle compaction must pass
    ``touch_activity=False`` to ``SessionStore.update_session`` so ``entry.updated_at`` is not bumped."""
    from agent.compaction.conversation_compression_manual import CompressRequest

    history = _make_history()
    compressed = [history[0], {"role": "assistant", "content": "compressed summary"}, history[-1]]
    runner = _make_runner(history)
    entry = runner.session_store.get_or_create_session.return_value
    agent_instance = MagicMock()
    agent_instance.session_id = entry.session_id
    agent_instance._cached_system_prompt = ""
    agent_instance.tools = None
    agent_instance._active_session_turn_lease_holder = None
    agent_instance._last_compaction_in_place = True
    agent_instance._compression_skipped_due_to_lock = False
    agent_instance.context_compressor.has_content_to_compress.return_value = True
    agent_instance._compress_context.return_value = (compressed, "")

    with (
        patch("gateway.run._resolve_runtime_agent_kwargs", return_value={"api_key": "test-key"}),
        patch("gateway.run._resolve_gateway_model", return_value="test-model"),
        patch("run_agent.AIAgent", return_value=agent_instance),
        patch("agent.model_metadata.estimate_request_tokens_rough", side_effect=lambda m, **_: 100 if m == history else 60),
    ):
        await runner._run_manual_compression(_make_source(), entry, history, CompressRequest(), trigger=trigger)

    runner.session_store.update_session.assert_called_once()
    assert runner.session_store.update_session.call_args.kwargs.get("touch_activity", True) is expect_touch


@pytest.mark.asyncio
@pytest.mark.parametrize("trigger", ["cache_expiry", None])
async def test_codex_app_server_dispatch_forwards_compaction_trigger(trigger):
    """#166359: the Codex app-server branch must forward ``trigger`` so background compaction
    stays off durable recency, while manual /compress (no trigger) keeps its semantics."""
    from agent.compaction.conversation_compression_manual import CompressRequest

    history = _make_history()
    runner = _make_runner(history)
    entry = runner.session_store.get_or_create_session.return_value
    agent = MagicMock()
    agent.context_compressor.compression_count = 0
    agent._compress_context.side_effect = lambda *a, **kw: setattr(agent.context_compressor, "compression_count", 1)
    runner._resolve_session_agent_runtime = lambda **kw: ("test-model", {"api_mode": "codex_app_server"})
    runner._cached_agent_for = lambda *a, **kw: agent

    await runner._run_manual_compression(_make_source(), entry, history, CompressRequest(), trigger=trigger)

    agent._compress_context.assert_called_once()
    assert agent._compress_context.call_args.kwargs["trigger"] == trigger
    assert agent._compress_context.call_args.kwargs["force"] is True

