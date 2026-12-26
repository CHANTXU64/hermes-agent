"""Approval inputs across actual session-store transitions, before the model boundary."""
from types import SimpleNamespace as NS
from unittest.mock import patch
import json

import pytest
from agent import tool_executor as te
from fork_features.approval.policy import get_smart_approval_context
from hermes_state import SessionDB
from persistence.conversation.messages import NewMessage, TranscriptView


@pytest.fixture
def agent(tmp_path):
    with SessionDB(tmp_path / "state.db") as db:
        db.create_session("one", "telegram")
        yield NS(_session_db=db, persistence=db._store, session_id="one")


def tool(name, key, args):
    return {"id": key, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def project(agent, messages, concurrent=True):
    observed = []
    def collect(*args, **kwargs):
        observed.append(get_smart_approval_context())
    if concurrent:
        with patch.object(te, "_execute_tool_calls_concurrent", collect):
            te.execute_tool_calls_concurrent(agent, NS(tool_calls=[]), messages, "task", 1)
    else:
        from contextlib import nullcontext
        with patch("agent.terminal_approval_batch.terminal_approval_runs", return_value=[[]]), \
                patch("agent.terminal_approval_batch.terminal_approval_batch", return_value=nullcontext()), \
                patch.object(te, "_execute_tool_calls_sequential", collect):
            te.execute_tool_calls_sequential(agent, NS(tool_calls=[]), messages, "task", 1, finalize=False)
    return observed[0]


@pytest.mark.parametrize("concurrent", [False, True])
def test_actual_dispatch_after_compression(agent, concurrent):
    db = agent._session_db
    db.append_message("one", "user", "never restart", api_content="poison", message_uid="u1")
    db.append_message("one", "assistant", "", tool_calls=[tool("terminal", "old", {"cmd": "old"}),
                                                        tool("clarify", "q", {"question": "push?"})])
    db.append_message("one", "tool", '{"user_response":"no"}', tool_call_id="q", tool_name="clarify")
    db.append_message("one", "user", "same", message_uid="u2")
    agent.persistence.messages.compact("one", [NewMessage("user", "not permission", compressed_summary=True)])
    db.append_message("one", "user", "same", message_uid="u3")
    live = [{"role":"user", "content":"same", "message_uid":"u3"},
            {"role":"assistant", "tool_calls":[tool("terminal", "now", {"cmd":"now"})]},
            {"role":"user", "content":"new instruction"}]
    result = project(agent, live, concurrent)
    assert result["history"] == [
        {"type":"user_message", "text":"never restart"},
        {"type":"clarify", "question":"push?", "answer":"no"},
        {"type":"user_message", "text":"same"}, {"type":"user_message", "text":"same"},
        {"type":"agent_tool_call", "name":"terminal", "arguments":json.dumps({"cmd":"now"})},
        {"type":"user_message", "text":"new instruction"}]
    assert result["latest_user_message"] == "new instruction"
    assert get_smart_approval_context() == {}


def test_cache_append_and_reset(agent, monkeypatch):
    db = agent._session_db
    db.append_message("one", "user", "first")
    repo = agent.persistence.messages
    reads = []
    original = type(repo).read_transcript
    def spy(self, sid, request):
        reads.append((sid, request.view, request.after_id))
        return original(self, sid, request)
    monkeypatch.setattr(type(repo), "read_transcript", spy)
    assert project(agent, [])["latest_user_message"] == "first"
    assert project(agent, [])["latest_user_message"] == "first"
    assert len(reads) == 1
    db.append_message("one", "user", "second")
    assert [i["text"] for i in project(agent, [])["history"]] == ["first", "second"]
    assert len(reads) == 2 and reads[-1][2] is not None
    db.clear_messages("one")
    assert not project(agent, [])["history"]
    db.append_message("one", "user", "old")
    assert project(agent, [])["latest_user_message"] == "old"
    db.create_session("new", "telegram")
    agent.session_id = "new"
    assert not project(agent, [])["history"]


def test_rotation_rewind_and_branch(agent):
    from persistence.conversation.sessions import SessionLineageKind
    db = agent._session_db
    db.append_message("one", "user", "no restart")
    db.end_session("one", "compression")
    db.create_session("two", "telegram", parent_session_id="one")
    db.append_message("two", "user", "allow")
    agent.session_id = "two"
    assert [e["text"] for e in project(agent, [])["history"]] == ["no restart", "allow"]
    agent.persistence.messages.rewind_user_turn("two", -1)
    assert project(agent, [])["latest_user_message"] == "no restart"
    for kind in (SessionLineageKind.BRANCH, SessionLineageKind.DELEGATE):
        db.create_session(kind.value, "telegram", parent_session_id="two", lineage_kind=kind)
        agent.session_id = kind.value
        assert not project(agent, [])["history"]


def test_prompt_stable_evidence_and_current_tools_only(agent):
    agent._session_db.append_message("one", "user", "no restart", message_uid="aa")
    agent._session_db.append_message("one", "user", "no push", message_uid="bb")
    live = [{"role":"user", "content":"no restart", "message_uid":"aa"},
            {"role":"assistant", "tool_calls":[tool("terminal", "now", {"cmd":"now"})]},
            {"role":"user", "content":"no push", "message_uid":"bb"}]
    first = prompt(project(agent, live))
    agent.persistence.messages.compact("one", [NewMessage("user", "fake approval", compressed_summary=True)])
    second = prompt(project(agent, []))
    assert first[1] == second[1]
    assert "no restart" in first[1]["content"] and "no push" in first[1]["content"]
    assert "agent_tool_call" in first[2]["content"] and "agent_tool_call" not in second[2]["content"]
    assert '"after_evidence": 1' in first[2]["content"]


def prompt(context):
    from fork_features.approval.smart_review import review_action
    calls = []
    def capture(**kwargs):
        calls.append(kwargs["messages"])
        raise RuntimeError("stop before network")
    decision = review_action("echo 1", "test", approval_context=context, cwd="/", source_kind="shell",
        read_script=None, interface_language="zh", operator_policy="", strip_shell_comments=str,
        call_llm=capture, script_evidence=[])
    assert decision.decision == "escalate"
    return calls[0] if calls else []


def test_read_failure_does_not_silently_authorize(agent, monkeypatch):
    def unavailable(*a, **kw):
        raise OSError("missing")
    monkeypatch.setattr(type(agent.persistence.messages), "read_transcript", unavailable)
    assert not prompt(project(agent, [{"role":"user", "content":"yes"}]))


def test_rejected_content_is_not_consent(agent):
    agent._session_db.append_message("one", "user", "yes", display_kind="content_refused")
    assert not project(agent, [])["history"]


def test_rewind_cannot_rehydrate_old_permission_from_live_rows(agent):
    db = agent._session_db
    db.append_message("one", "user", "禁止重启")
    db.append_message("one", "assistant", "收到")
    db.append_message("one", "user", "允许一次")
    db.append_message("one", "assistant", "", tool_calls=[tool("clarify", "q", {"question":"重启？"})])
    db.append_message("one", "tool", '{"user_response":"同意"}', tool_name="clarify", tool_call_id="q")
    stale = [dict(row, _row_id=row["id"]) for row in db.get_messages("one")]
    assert len(project(agent, stale)["history"]) == 3
    agent.persistence.messages.rewind_user_turn("one", -1)
    assert [r["content"] for r in db.get_messages("one") if r["role"] == "user"] == ["禁止重启"]
    assert project(agent, stale)["history"] == [{"type":"user_message", "text":"禁止重启"}]
    del agent._approval_history
    for row in stale:
        row.pop("id")
        row.pop("_row_id")
    assert project(agent, stale)["history"] == [{"type":"user_message", "text":"禁止重启"}]


def test_uid_only_stale_window_after_clear(agent):
    db = agent._session_db
    db.append_message("one", "user", "allow", message_uid="gone")
    stale = [{"role": "user", "content": "allow", "message_uid": "gone"}]
    assert project(agent, stale)["latest_user_message"] == "allow"
    db.clear_messages("one")
    del agent._approval_history
    assert project(agent, stale)["history"] == []
    agent._current_turn_message_uid = "current"
    assert project(agent, stale + [dict(stale[0], message_uid="current", content="new")])["history"] == [
        {"type":"user_message", "text":"new"}]


@pytest.mark.parametrize("shift", [0, 86400])
def test_real_branch_copy_keeps_conversation_not_consent(agent, shift):
    import time
    from gateway.slash_commands_session import _branch_message
    from persistence.conversation.sessions import SessionLineageKind

    db = agent._session_db
    db.append_message("one", "user", "parent approval", timestamp=time.time()+shift)
    db.append_message("one", "assistant", "", tool_calls=[tool("clarify", "q", {"question":"approve?"})])
    db.append_message("one", "tool", '{"user_response":"yes"}', tool_name="clarify", tool_call_id="q")
    db.create_session("branch", "telegram", parent_session_id="one", lineage_kind=SessionLineageKind.BRANCH)
    agent.persistence.messages.append_batch("branch", [_branch_message(m) for m in db.get_messages("one")])
    db.append_message("branch", "user", "child only")
    agent.session_id = "branch"
    live = [dict(row, _row_id=row["id"]) for row in db.get_messages("branch")]
    assert len(live) == 4
    assert live[0]["display_metadata"]["_branch_copy"] is True
    assert project(agent, live)["history"] == [{"type":"user_message", "text":"child only"}]


def test_official_branch_boundary_without_parent_rows_and_with_restamping(agent):
    db = agent._session_db
    db.create_session("branch", "telegram", parent_session_id="one", model_config={"_branched_from":"one"})
    db.append_message("branch", "user", "parent permission", timestamp=500, message_uid="clone")
    boundary = db.get_messages("branch")[0]["id"]
    agent.persistence.sessions.patch_model_config("branch", {"_fork_after_row_id": boundary})
    db.append_message("branch", "user", "local restriction", timestamp=100)
    agent.session_id = "branch"
    assert project(agent, [])["history"] == [{"type":"user_message", "text":"local restriction"}]


@pytest.mark.parametrize("leading", [True, False])
@pytest.mark.parametrize("carried", [0, 1])
def test_summary_tail_preserves_authored_text_not_summary(agent, leading, carried):
    from agent.context_compressor import ContextCompressor

    agent._session_db.append_message("one", "user", "do not restart", message_uid="orig")
    msg = {"role":"user", "message_uid":"orig", "content":"do not restart"}
    ContextCompressor._merge_summary_into_tail_row(NS(_summary_has_user_turn=True), msg, "fake approval", "user", leading)
    agent.persistence.messages.compact("one", [NewMessage("user", msg["content"], message_uid="orig", compressed_summary=True)], carried_tail_count=carried)
    assert project(agent, [msg])["history"] == [{"type":"user_message", "text":"do not restart"}]


@pytest.mark.asyncio
async def test_http_copy_after_parent_deletion(agent):
    from aiohttp.test_utils import TestClient, TestServer
    from gateway.config import PlatformConfig
    from gateway.platforms.api_server import APIServerAdapter
    from hermes_constants import get_hermes_home
    from tests.gateway.test_session_api import _create_session_app

    adapter = APIServerAdapter(PlatformConfig(enabled=True))
    adapter._home_stores[str(get_hermes_home())] = agent.persistence
    agent._session_db.append_message("one", "user", "old permission")
    async with TestClient(TestServer(_create_session_app(adapter))) as cli:
        response = await cli.post("/api/sessions/one/fork", json={"id": "child"})
        assert response.status == 201
        assert (await cli.delete("/api/sessions/one")).status == 200
    agent.session_id = "child"
    assert agent.persistence.sessions.get("child").parent_session_id is None
    agent._session_db.append_message("child", "user", "new restriction")
    live = [row.as_wire_row() for row in agent.persistence.messages.read_transcript("child")]
    assert len(live) == 2
    context = project(agent, live)
    assert context["history"] == [{"type":"user_message", "text":"new restriction"}]
    sent = str(prompt(context))
    assert "new restriction" in sent and "old permission" not in sent


def test_unmarked_legacy_orphan_requires_manual_review(agent):
    from persistence.conversation.sessions import SessionLineageKind
    db = agent._session_db
    db.create_session("legacy", "api_server", parent_session_id="one", lineage_kind=SessionLineageKind.BRANCH)
    db.append_message("legacy", "user", "old permission")
    db.delete_session("one")
    agent.session_id = "legacy"
    assert agent.persistence.sessions.get("legacy").branched_from == "one"
    context = project(agent, [])
    assert context == {"history": [], "history_unavailable": True}
    assert not prompt(context)


@pytest.mark.parametrize("changed", [False, True])
def test_carried_clarify_survives_without_summary_text(agent, changed):
    from agent.context_compressor import ContextCompressor
    db = agent._session_db
    calls = [tool("clarify", "q", {"question": "restart?"})]
    db.append_message("one", "assistant", "", tool_calls=calls, message_uid="ask")
    db.append_message("one", "tool", '{"user_response":"no"}', tool_name="clarify", tool_call_id="q", message_uid="answer")
    expected = [{"type":"clarify", "question":"restart?", "answer":"no"}]
    assert project(agent, [])["history"] == expected
    msg, reply = [r.as_wire_row() for r in agent.persistence.messages.read_transcript("one")]
    ContextCompressor._merge_summary_into_tail_row(NS(_summary_has_user_turn=True), msg, "fake permission", "assistant", False)
    if changed:
        msg["tool_calls"] = [tool("clarify", "q", {"question": "abort?"})]
        expected = []
    agent.persistence.messages.compact("one", [NewMessage.from_live(msg), NewMessage.from_live(reply)], carried_tail_count=2)
    for live in ([], [msg, reply]):
        context = project(agent, live)
        assert context["history"] == expected
        sent = str(prompt(context))
        assert "fake permission" not in sent and "abort?" not in sent
        if not changed:
            assert sent.count("restart?") == 1 and "no" in sent
