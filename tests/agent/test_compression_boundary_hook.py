"""Test: the context engine is notified of a compression-boundary rollover.

When _compress_context rotates session_id (compression split), the active
context engine receives on_session_start(new_sid, boundary_reason="compression",
old_session_id=<old>). This lets plugin engines (e.g. hermes-lcm) preserve
DAG lineage across the split instead of treating it as a fresh /new.

See hermes-lcm#68: after Hermes compresses and mints a new physical session,
LCM was losing continuity (compression_count: 1, store_messages: 0,
dag_nodes: 0). With boundary_reason="compression" plugins can distinguish
this from a real user-initiated /new.
"""

import copy
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from agent.conversation_compression import finalize_context_engine_compression_notification
from fork_features.request_fork import FrozenRequest
from tests.fixtures.storage_read import conversation
from tests.fixtures.storage_seed import seed_session
from tests.gateway.fixtures.storage_handles import close_storage_handles, storage_handle

class TestCompressionBoundaryHook:
    def _make_agent(self, session_db):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            from run_agent import AIAgent
            agent = AIAgent(
                api_key="test-key",
                base_url="https://openrouter.ai/api/v1",
                model="test/model",
                quiet_mode=True,
                persistence=session_db,
                session_id="original-session",
                skip_context_files=True,
                skip_memory=True,
            )
            # ROTATION fallback — pin in_place=False regardless of default (#38763).
            agent.compression_in_place = False
            return agent

    def test_on_session_start_called_with_compression_boundary(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(db)

            # Stub the context compressor: we only need to observe the hook.
            compressor = MagicMock()
            compressor.compress.return_value = [
                {"role": "user", "content": "[CONTEXT COMPACTION] summary"},
                {"role": "user", "content": "tail question"},
            ]
            compressor.compression_count = 1
            compressor.last_prompt_tokens = 0
            compressor.last_completion_tokens = 0
            # Avoid the summary-error warning path
            compressor._last_summary_error = None
            # MagicMock auto-creates truthy attrs; explicitly clear the abort
            # flag so the post-compress abort branch in
            # conversation_compression.py does not short-circuit before the
            # session-id rotation we are asserting on.
            compressor._last_compress_aborted = False
            agent.context_compressor = compressor

            original_sid = agent.session_id
            messages = [
                {"role": "user", "content": f"m{i}"} for i in range(10)
            ]

            agent._compress_context(messages, "sys", approx_tokens=10_000)

            # Session_id rotated
            assert agent.session_id != original_sid, \
                "compression should rotate session_id when session_db is set"

            # Hook fired with boundary_reason="compression" and old_session_id
            calls = [
                c for c in compressor.on_session_start.call_args_list
            ]
            assert calls, "on_session_start was never called on the context engine"
            # Find the compression boundary call (there may be others from init)
            comp_calls = [
                c for c in calls
                if c.kwargs.get("boundary_reason") == "compression"
            ]
            assert comp_calls, (
                f"Expected an on_session_start call with "
                f"boundary_reason='compression', got {calls!r}"
            )
            call = comp_calls[-1]
            # Positional new session_id
            assert call.args and call.args[0] == agent.session_id, \
                f"Expected new session_id as first positional arg, got {call!r}"
            assert call.kwargs.get("old_session_id") == original_sid, \
                f"Expected old_session_id={original_sid!r}, got {call.kwargs!r}"
            assert len(comp_calls) == 1

    def test_automatic_notification_follows_core_persistence(self):
        events = []
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(db)
            compressor = MagicMock()
            compressor.compress.return_value = [
                {"role": "user", "content": "summary"}
            ]
            compressor.compression_count = 1
            compressor.last_prompt_tokens = 0
            compressor.last_completion_tokens = 0
            compressor._last_summary_error = None
            compressor._last_compress_aborted = False
            compressor.on_session_start.side_effect = (
                lambda *_args, **kwargs: events.append(
                    kwargs.get("boundary_reason")
                )
            )
            agent.context_compressor = compressor
            original_publish = db.lineage.publish_compression_child

            def _record_publish(*args, **kwargs):
                result = original_publish(*args, **kwargs)
                events.append("persist")
                return result

            with patch.object(
                db.lineage, "publish_compression_child", side_effect=_record_publish
            ):
                agent._compress_context(
                    [{"role": "user", "content": "request"}],
                    "sys",
                    approx_tokens=100,
                )

            assert events == ["persist", "compression"]

    def test_failure_before_persistence_does_not_notify(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(db)
            compressor = MagicMock()
            compressor.compress.side_effect = RuntimeError("synthetic compression failure")
            agent.context_compressor = compressor

            with pytest.raises(RuntimeError, match="synthetic compression failure"):
                agent._compress_context(
                    [{"role": "user", "content": "request"}],
                    "sys",
                    approx_tokens=100,
                )

            compressor.on_session_start.assert_not_called()

    def test_no_progress_does_not_notify(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(db)
            compressor = MagicMock()
            compressor.compress.side_effect = lambda messages, **_kwargs: messages
            compressor._last_compress_aborted = False
            agent.context_compressor = compressor
            messages = [{"role": "user", "content": "request"}]

            returned, _ = agent._compress_context(
                messages,
                "sys",
                approx_tokens=100,
            )

            assert returned is messages
            compressor.on_session_start.assert_not_called()

    def test_no_hook_when_no_session_db(self):
        """Without session_db, session_id does not rotate and the hook is not fired."""
        from run_agent import AIAgent
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            agent = AIAgent(
                api_key="test-key",
                base_url="https://openrouter.ai/api/v1",
                model="test/model",
                quiet_mode=True,
                session_db=None,
                session_id="original-session",
                skip_context_files=True,
                skip_memory=True,
            )

        compressor = MagicMock()
        compressor.compress.return_value = [{"role": "user", "content": "x"}]
        compressor.compression_count = 1
        compressor.last_prompt_tokens = 0
        compressor.last_completion_tokens = 0
        compressor._last_summary_error = None
        agent.context_compressor = compressor

        original_sid = agent.session_id
        agent._compress_context([{"role": "user", "content": "m"}], "sys", approx_tokens=100)

        # No DB => no rotation => no compression-boundary hook
        assert agent.session_id == original_sid
        comp_calls = [
            c for c in compressor.on_session_start.call_args_list
            if c.kwargs.get("boundary_reason") == "compression"
        ]
        assert not comp_calls, (
            f"No compression hook should fire without session_db rotation, "
            f"got {comp_calls!r}"
        )

    def test_hook_failure_does_not_break_compression(self):
        """If the context engine raises from on_session_start, compression still completes."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(db)

            compressor = MagicMock()
            compressor.compress.return_value = [{"role": "user", "content": "summary"}]
            compressor.compression_count = 1
            compressor.last_prompt_tokens = 0
            compressor.last_completion_tokens = 0
            compressor._last_summary_error = None
            compressor._last_compress_aborted = False

            # Raise only on the compression-boundary call, not on earlier calls.
            def _raise_on_compression(*args, **kwargs):
                if kwargs.get("boundary_reason") == "compression":
                    raise RuntimeError("plugin exploded")
            compressor.on_session_start.side_effect = _raise_on_compression
            agent.context_compressor = compressor

            original_sid = agent.session_id

            # Must not raise. Input must be large enough that the fake
            # compressor's one-message summary is a genuine shrink — the
            # no-growth commit guard refuses to rotate on transcript growth.
            compressed, _prompt = agent._compress_context(
                [{"role": "user", "content": "m" * 400}], "sys", approx_tokens=100
            )
            assert compressed
            assert agent.session_id != original_sid

class TestSessionCompressEvent:
    """The session:compress event_callback fires after a compression split."""

    def _make_agent(self, session_db, event_callback=None):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            from run_agent import AIAgent
            agent = AIAgent(
                api_key="test-key",
                base_url="https://openrouter.ai/api/v1",
                model="test/model",
                quiet_mode=True,
                persistence=session_db,
                session_id="original-session",
                skip_context_files=True,
                skip_memory=True,
                event_callback=event_callback,
            )
            # ROTATION fallback — pin in_place=False regardless of default (#38763).
            agent.compression_in_place = False
            return agent

    def _stub_compressor(self):
        compressor = MagicMock()
        compressor.compress.return_value = [
            {"role": "user", "content": "[CONTEXT COMPACTION] summary"},
            {"role": "user", "content": "tail"},
        ]
        compressor.compression_count = 1
        compressor.last_prompt_tokens = 0
        compressor.last_completion_tokens = 0
        compressor._last_summary_error = None
        compressor._last_compress_aborted = False
        return compressor

    def test_event_emitted_on_compression(self):
        events = []
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(
                db, event_callback=lambda et, ctx: events.append((et, ctx))
            )
            original_sid = agent.session_id
            agent.context_compressor = self._stub_compressor()

            agent._compress_context(
                [{"role": "user", "content": f"m{i}"} for i in range(10)],
                "sys",
                approx_tokens=10_000,
            )

            compress_events = [e for e in events if e[0] == "session:compress"]
            assert compress_events, f"session:compress not emitted, got {events!r}"
            _, ctx = compress_events[-1]
            assert ctx["session_id"] == agent.session_id
            assert ctx["old_session_id"] == original_sid
            assert ctx["compression_count"] == 1


def _frozen_request(messages, tools):
    return FrozenRequest(
        body={"model": "test", "input": messages, "tools": tools},
        fidelity="prepared_parent",
        captured_session_id="original-session",
    )


class TestGenericCompressionLifecycleHooks:
    def _make_agent(self, session_db):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
            from run_agent import AIAgent

            agent = AIAgent(
                api_key="test-key",
                base_url="https://openrouter.ai/api/v1",
                model="test/model",
                quiet_mode=True,
                persistence=session_db,
                session_id="lifecycle-session",
                skip_context_files=True,
                skip_memory=True,
            )
        agent._compression_feasibility_checked = True
        agent.compression_in_place = True
        agent.api_mode = "codex_responses"
        if session_db is not None:
            seed_session(session_db, agent.session_id, "cli")
        return agent

    @staticmethod
    def _stub_compressor(events, *, outcome="success"):
        compressor = MagicMock()

        def _compress(messages, **_kwargs):
            events.append(("compress", {}))
            if outcome == "error":
                raise RuntimeError("synthetic lifecycle failure")
            if outcome == "no_progress":
                return messages
            return [{"role": "user", "content": "summary"}]

        compressor.compress.side_effect = _compress
        compressor.compression_count = 1
        compressor.last_prompt_tokens = 0
        compressor.last_completion_tokens = 0
        compressor._last_summary_error = None
        compressor._last_compress_aborted = False
        compressor._last_compression_made_progress = outcome == "success"
        compressor._last_summary_fallback_used = False
        compressor._last_feasibility_skip = False
        return compressor

    def test_start_precedes_summary_and_finish_follows_durable_commit(self, tmp_path, monkeypatch, caplog):
        from hermes_cli import plugins
        from hermes_cli.plugins_manifest import PluginManifest

        # Load an actual local plugin package; only provider inference is stubbed.
        plugin_dir = tmp_path / "continuity-probe"
        plugin_dir.mkdir()
        (plugin_dir / "__init__.py").write_text(
            """events = []
service = None

def register(ctx):
    global service
    service = ctx.request_fork
    def start(messages, request_messages, tools, compression_id):
        events.append(('start', compression_id, request_messages, tools, service.capture_current()))
        messages[0]['content'] = 'mutation of private hook snapshot'
    def prepare(compression_id, max_context_chars):
        events.append(('prepare', compression_id, max_context_chars))
        return {'source': 'continuity-probe', 'context': 'recovery-sentinel'}
    def finish(compression_id, outcome, persistent_context_source, session_id, old_session_id):
        events.append(('finish', compression_id, outcome, persistent_context_source, session_id, old_session_id))
    def post_compaction(session_id):
        events.append(('post_compaction', session_id))
    ctx.register_hook('on_compression_start', start)
    ctx.register_hook('on_compression_prepare_commit', prepare)
    ctx.register_hook('on_compression_finish', finish)
    ctx.register_hook('post_compaction', post_compaction)
    ctx.register_hook('on_session_reset_complete', lambda session_id: None)
    ctx.register_hook('on_session_delete', lambda session_id: None)
""",
            encoding="utf-8",
        )
        manager = plugins.PluginManager(scope_key=str(tmp_path))
        manager._load_plugin(PluginManifest(name="continuity-probe", source="user", path=str(plugin_dir)))
        loaded = manager._plugins["continuity-probe"]
        assert loaded.error is None
        assert "registered unknown hook" not in caplog.text
        monkeypatch.setattr(plugins, "_delivery_manager", lambda: manager)
        module = loaded.module
        db = storage_handle(tmp_path)
        agent = self._make_agent(db)
        agent.context_compressor = self._stub_compressor(module.events)
        request_messages = [{"role": "user", "content": "EXACT REQUEST A"}]
        request_tools = [{"type": "function", "name": "read_file", "parameters": {}}]
        request = _frozen_request(request_messages, request_tools)
        original_body = request.clone_body()
        from agent.compaction import conversation_compression_archive as archive
        real_commit = archive.commit_compaction

        def record_commit(*args, **kwargs):
            result = real_commit(*args, **kwargs)
            persisted = conversation(db, agent.session_id)
            assert any("recovery-sentinel" in row["content"] and row["display_kind"] == "hidden" for row in persisted)
            module.events.append(("persist",))
            return result

        monkeypatch.setattr(archive, "commit_compaction", record_commit)
        history = [{"role": "user", "content": "TRANSCRIPT " * 100}]
        try:
            agent._compress_context(history, "sys", approx_tokens=100, request_fork=request)
            assert [event[0] for event in module.events] == [
                "start", "compress", "prepare", "persist", "post_compaction", "finish",
            ]
            _, attempt, captured_messages, captured_tools, captured = module.events[0]
            assert captured is not None
            assert captured_messages == request_messages
            assert captured_tools == request_tools
            assert module.events[2] == ("prepare", attempt, 64_000)
            assert module.events[-1] == ("finish", attempt, "committed", "continuity-probe", agent.session_id, agent.session_id)
            assert request.clone_body() == original_body
            assert history[0]["content"] == "TRANSCRIPT " * 100
            with pytest.raises(RuntimeError, match="only inside on_compression_start"):
                module.service.capture_current()
        finally:
            agent.close()
            manager.unload()

    def test_manual_outer_commit_defers_finish_until_host_finalizes(self):
        lifecycle = []
        with tempfile.TemporaryDirectory() as tmpdir:
            db = storage_handle(Path(tmpdir))
            agent = self._make_agent(db)
            agent.context_compressor = self._stub_compressor([])

            with (
                patch("hermes_cli.lifecycle.has_hook", return_value=True),
                patch(
                    "hermes_cli.lifecycle.invoke_hook",
                    side_effect=lambda name, **payload: lifecycle.append(
                        (name, copy.deepcopy(payload))
                    ),
                ),
            ):
                agent._compress_context(
                    [{"role": "user", "content": "TRANSCRIPT"}],
                    "sys",
                    approx_tokens=100,
                    force=True,
                    defer_context_engine_notification=True,
                    request_fork=_frozen_request(
                        [{"role": "user", "content": "REQUEST A"}],
                        [],
                    ),
                )

                assert [name for name, _ in lifecycle] == [
                    "on_compression_start",
                    "on_compression_prepare_commit",
                    "post_compaction",
                ]
                finalize_context_engine_compression_notification(
                    agent,
                    committed=True,
                )

        assert [name for name, _ in lifecycle] == [
            "on_compression_start",
            "on_compression_prepare_commit",
            "post_compaction",
            "on_compression_finish",
        ]
        assert lifecycle[-1][1]["outcome"] == "committed"

    @pytest.mark.parametrize(
        ("compressor_outcome", "expected_outcome", "expected_reason"),
        [
            ("no_progress", "aborted", "no_progress"),
            ("error", "failed", "RuntimeError"),
        ],
    )
    def test_started_compression_always_emits_one_terminal_outcome(
        self,
        compressor_outcome,
        expected_outcome,
        expected_reason,
    ):
        events = []
        agent = self._make_agent(None)
        agent.context_compressor = self._stub_compressor(
            events, outcome=compressor_outcome
        )

        def _invoke(name, **kwargs):
            events.append((name, copy.deepcopy(kwargs)))
            return []

        def _run():
            return agent._compress_context(
                [{"role": "user", "content": "TRANSCRIPT"}],
                "sys",
                approx_tokens=100,
                request_fork=_frozen_request(
                    [{"role": "user", "content": "REQUEST A"}],
                    [],
                ),
            )

        with (
            patch("hermes_cli.lifecycle.has_hook", return_value=True),
            patch("hermes_cli.lifecycle.invoke_hook", side_effect=_invoke),
        ):
            if compressor_outcome == "error":
                with pytest.raises(RuntimeError, match="synthetic lifecycle failure"):
                    _run()
            else:
                _run()

        lifecycle = [item for item in events if item[0].startswith("on_compression_")]
        assert [name for name, _ in lifecycle] == [
            "on_compression_start",
            "on_compression_finish",
        ]
        assert lifecycle[-1][1]["outcome"] == expected_outcome
        assert expected_reason in lifecycle[-1][1]["reason"]
