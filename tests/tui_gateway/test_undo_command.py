"""Tests for /undo handling in tui_gateway.

The TUI routes ``/undo`` through ``command.dispatch`` (it's in
``_PENDING_INPUT_COMMANDS`` because the CLI handler queues input the
slash-worker subprocess can't read). The server handles it directly,
mutates the session store to soft-delete rows, refreshes the in-memory session
history, fires the dedicated memory rewind hook in the session profile, and
returns ``{"type": "prefill", "message": <text>, "notice": ...}`` so
the Ink client drops the message into the composer for editing.

``/undo N`` backs up N user turns at once (default 1). See issue #21910.
"""

from __future__ import annotations

import importlib
import sys
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from tests.fixtures.storage_read import conversation
from tests.fixtures.storage_seed import seed_messages, seed_session
from tests.gateway.fixtures.storage_handles import close_storage_handles, storage_handle


@pytest.fixture()
def hermes_home(tmp_path, monkeypatch):
    home = tmp_path / ".hermes"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HERMES_HOME", str(home))
    yield home


@pytest.fixture()
def server(hermes_home):
    # Mocks are scoped to the initial import only (see
    # tests/tui_gateway/test_protocol.py for the rationale).
    with patch.dict(
        "sys.modules",
        {
            "hermes_cli.env_loader": MagicMock(),
            "hermes_cli.banner": MagicMock(),
        },
    ):
        mod = importlib.import_module("tui_gateway.server")

    # ``patch.dict`` removes modules first imported inside its scope when the
    # scope exits. Keep the initialized gateway cached so every test in this
    # file shares one RPC registry/module state, as the cleanup below assumes.
    sys.modules.setdefault("tui_gateway.server", mod)

    methods = dict(mod._methods)
    yield mod
    # Restore in place instead of clear+reload: importlib.reload
    # re-registers atexit hooks (duplicate ThreadPoolExecutor shutdowns
    # race the stderr buffer at interpreter exit — same class as PR #34217)
    # and re-captures module-level paths like _hermes_home against this
    # test's soon-deleted tmpdir, breaking later files in the same process.
    mod._methods.clear()
    mod._methods.update(methods)
    mod._sessions.clear()
    __import__("tui_gateway.server_requests", fromlist=["x"]).reset_for_tests()
    mod._db = None


@pytest.fixture()
def db(hermes_home):
    return storage_handle(hermes_home)


@pytest.fixture()
def session_with_history(server, db):
    """Build a session with 3 user turns + assistant replies persisted in DB."""
    sid = "sid-undo"
    session_key = "tui-undo-1"
    seed_session(db, session_key, "tui")
    for i in range(1, 4):
        seed_messages(db, session_key, {"role": "user", "content": f"question {i}"},
                      {"role": "assistant", "content": f"answer {i}"})
    history = conversation(db, session_key)
    agent = MagicMock()
    agent._memory_manager = MagicMock()
    agent._last_flushed_db_idx = len(history)
    s = {
        "session_key": session_key,
        "history": list(history),
        "history_lock": threading.Lock(),
        "history_version": 0,
        "running": False,
        "agent": agent,
        "attached_images": [],
        "cols": 120,
    }
    server._sessions[sid] = s
    # Wire the DB cache so _get_db() returns our fixture.
    server._db = db
    return sid, session_key, s, agent


def _call(server, method, **params):
    return server._methods[method](1, params)


def test_undo_returns_prefill_with_target_text(server, session_with_history):
    sid, _session_key, s, _agent = session_with_history
    resp = _call(server, "command.dispatch", session_id=sid, name="undo", arg="")
    result = resp["result"]
    assert result["type"] == "prefill"
    # Default /undo backs up one user turn — "question 3"
    assert result["message"] == "question 3"
    assert s["history"]
    assert all("_row_id" in message for message in s["history"])


def test_undo_truncates_in_memory_history(server, session_with_history, db):
    sid, session_key, s, agent = session_with_history
    _call(server, "command.dispatch", session_id=sid, name="undo", arg="")
    assert len(s["history"]) == 4
    assert [m["role"] for m in s["history"]] == [
        "user", "assistant", "user", "assistant",
    ]
    assert s["history_version"] == 1


def test_undo_n_backs_up_multiple_turns(server, session_with_history, db):
    sid, session_key, s, agent = session_with_history
    resp = _call(server, "command.dispatch", session_id=sid, name="undo", arg="2")
    result = resp["result"]
    assert result["type"] == "prefill"
    assert result["message"] == "question 2"
    assert "2 turns" in result["notice"]
    assert len(s["history"]) == 2
    assert [m["role"] for m in s["history"]] == ["user", "assistant"]


def test_undo_n_clamps_to_oldest_turn(server, session_with_history, db):
    sid, session_key, s, agent = session_with_history
    resp = _call(server, "command.dispatch", session_id=sid, name="undo", arg="99")
    assert resp["result"]["message"] == "question 1"
    assert len(s["history"]) == 0


def test_undo_rejects_invalid_count(server, session_with_history):
    sid, _, _, _ = session_with_history
    resp = _call(server, "command.dispatch", session_id=sid, name="undo", arg="abc")
    assert "error" in resp
    assert "invalid count" in resp["error"]["message"].lower()


def test_undo_soft_deletes_rows_in_db(server, session_with_history, db):
    sid, session_key, _, _ = session_with_history
    _call(server, "command.dispatch", session_id=sid, name="undo", arg="")
    from persistence.conversation.messages import TranscriptRead, TranscriptView
    from tests.fixtures.storage_read import session_row, transcript_rows

    all_rows = transcript_rows(db, session_key, TranscriptRead(view=TranscriptView.ALL))
    assert len(all_rows) == 6
    assert len(transcript_rows(db, session_key)) == 4
    session = session_row(db, session_key)
    assert session is not None and session["rewind_count"] == 1


def test_undo_notifies_memory_provider(server, session_with_history):
    sid, session_key, _, agent = session_with_history
    _call(server, "command.dispatch", session_id=sid, name="undo", arg="")
    agent._memory_manager.on_session_rewind.assert_called_once_with(
        session_key,
        turns_undone=1,
    )
    agent._memory_manager.on_session_switch.assert_not_called()


def test_undo_refuses_when_session_busy(server, session_with_history):
    sid, _, s, _ = session_with_history
    s["running"] = True
    resp = _call(server, "command.dispatch", session_id=sid, name="undo", arg="")
    assert "error" in resp
    assert "busy" in resp["error"]["message"].lower()


def test_undo_errors_when_no_active_session(server):
    resp = _call(server, "command.dispatch", session_id="no-such-sid", name="undo", arg="")
    assert "error" in resp
    assert "no active session" in resp["error"]["message"].lower()


def test_undo_in_pending_input_commands(server):
    assert "undo" in server._PENDING_INPUT_COMMANDS


def test_undo_notifies_memory_providers_from_the_session_profile(server, session_with_history):
    # On a multiplexed process the memory manager refuses a hook whose caller names no profile, so a
    # launch-profile session's /undo must enter the session's profile scope before notifying it.
    from agent.memory_caller_scope import _explicit_caller_home
    from agent.secret_scope import reset_multiplex_context, set_multiplex_context
    sid, _session_key, _s, agent = session_with_history
    callers = []
    agent._memory_manager.on_session_rewind.side_effect = lambda *a, **k: callers.append(_explicit_caller_home())
    token = set_multiplex_context(True)
    try:
        assert _call(server, "command.dispatch", session_id=sid, name="undo", arg="")["result"]["type"] == "prefill"
    finally:
        reset_multiplex_context(token)
    assert len(callers) == 1 and callers[0] is not None, callers
