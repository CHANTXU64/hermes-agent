"""One agent-local approval projection. Never store tool output or model context as consent."""
from dataclasses import dataclass

from persistence import RowVisibility
from persistence.conversation.messages import CONTENT_REFUSED_DISPLAY_KIND, TranscriptRead, TranscriptView
from persistence.conversation.sessions import SessionLineageKind
from session_rules.turns import _strip_context_summary_handoff_message

from .policy import _tool_call_parts


@dataclass(frozen=True)
class _History:
    store: object
    sid: str
    revision: object
    rows: tuple
    pending: frozenset
    excluded: frozenset
    inherited: frozenset


def _branch_sources(store, root_id):
    """Identify pre-marker copies by original identity, not relative wall time.

    CLI preserves UIDs; Gateway/TUI can mint new UIDs but copy the exact
    stored timestamp and role. Never put a parent's message text into review.
    """
    root = store.sessions.get(root_id)
    if root is None:
        return frozenset()
    if root.fork_after_row_id is not None:
        # Native Desktop and authority branches have a durable copy boundary.
        # Keep their copied UIDs even if compaction has since replaced the rows.
        copied = store.messages.read_transcript(root_id, TranscriptRead(view=TranscriptView.ALL, tool_preview_chars=1))
        return frozenset(key for item in copied if item.id <= root.fork_after_row_id
                         for key in (item.message_uid, (item.role, item.timestamp)) if key)
    if root.branched_from and not root.parent_session_id:
        # Deletion clears the FK but leaves the durable branch marker. A
        # pre-upgrade orphan without a boundary cannot establish provenance.
        rows = store.messages.read_transcript(root_id, TranscriptRead(view=TranscriptView.ALL, tool_preview_chars=1))
        marked = [r for r in rows if (r.display_metadata or {}).get("_branch_copy")]
        if not marked:
            raise RuntimeError("cannot establish approval history for detached legacy branch")
        return frozenset(r.message_uid for r in marked if r.message_uid)
    if not root.parent_session_id or root.lineage_kind not in (SessionLineageKind.BRANCH, SessionLineageKind.DELEGATE):
        return frozenset()
    keys = set()
    request = TranscriptRead(view=TranscriptView.ALL, include_lineage=True, tool_preview_chars=1)
    for item in store.messages.read_transcript(root.parent_session_id, request):
        if item.message_uid:
            keys.add(item.message_uid)
        keys.add((item.role, item.timestamp))
    return frozenset(keys)


def _carried_original(original, carrier):
    # In-place compression retires the retained tail as REWOUND. Do not
    # accept that visibility alone: prove the live replacement carries the
    # same UID and the exact authored payload, in either host merge layout.
    if original.id >= carrier.id:
        return False
    if original.role == "assistant":
        # Summary text is not evidence. Only recover an unchanged structured
        # question; its answer must still come from a surviving tool row.
        calls = [_tool_call_parts(c) for c in original.tool_calls or ()]
        return any(key and name == "clarify" for key, name, _ in calls) and calls == [
            _tool_call_parts(c) for c in carrier.tool_calls or ()]
    if original.role != "user":
        return False
    unwrapped = _strip_context_summary_handoff_message(carrier.as_wire_row())
    if not unwrapped:
        return False
    actual, expected = unwrapped.get("content"), original.content
    if isinstance(actual, str) and isinstance(expected, str):
        return bool(actual.strip()) and actual.strip() == expected.strip()
    return actual == expected


def _read(agent, store, sid):
    repo = store.messages
    old = getattr(agent, "_approval_history", None)
    stamp = repo.conversation_revision(sid, include_lineage=True)
    if not isinstance(old, _History) or old.store is not store or old.sid != sid:
        old = None
    if old and old.revision == stamp:
        return old
    # Only use an ACTIVE keyset page for proven append-only updates. DISPLAY
    # folds archived duplicates and excludes undone rows on every rebuild.
    delta = False
    if old:
        prev = old.revision
        delta = (stamp.lineage_ids == prev.lineage_ids and
                 stamp.transcript_revision == prev.transcript_revision and
                 stamp.active_count > prev.active_count and stamp.max_active_id > prev.max_active_id)
    if delta:
        fresh = repo.read_transcript(sid, TranscriptRead(after_id=prev.max_active_id))
        delta = len(fresh) == stamp.active_count - prev.active_count
    if not delta:
        fresh = repo.read_transcript(sid, TranscriptRead(view=TranscriptView.DISPLAY, include_lineage=True))
    cached = old if delta else None
    inherited = cached.inherited if cached else _branch_sources(store, (stamp.lineage_ids or (sid,))[0])
    excluded = set(cached.excluded) if cached else set()
    originals = {}
    if not delta and repo.transcript_cursor_state(sid, stamp.max_active_id, stamp.lineage_ids)[1]:
        # DISPLAY prefers the live summary carrier. Only an archived original
        # with the same durable identity can supply its human words, not text
        # delimited by model-written markers or the cached provider payload.
        wanted = {(r.role, r.message_uid): r for r in fresh if r.compressed_summary and r.message_uid}
        for segment in stamp.lineage_ids:
            archived = TranscriptRead(view=TranscriptView.ALL, tool_preview_chars=1, extra_whole_tool_names=frozenset({"clarify"}))
            for row in repo.read_transcript(segment, archived):
                # A resumed window can keep only UIDs, without local row ids.
                if row.visibility == RowVisibility.REWOUND and row.message_uid:
                    excluded.add(row.message_uid)
                key = (row.role, row.message_uid)
                if (key in wanted and not row.compressed_summary and
                        row.visibility in (RowVisibility.COMPACTION_ARCHIVED, RowVisibility.REWOUND) and
                        _carried_original(row, wanted[key])):
                    originals[key] = row
    pending = set(cached.pending) if cached else set()
    rows = list(cached.rows) if cached else []
    for shown in fresh:
        item = originals.get((shown.role, shown.message_uid), shown) if shown.compressed_summary else shown
        if (item.compressed_summary or item.display_kind == CONTENT_REFUSED_DISPLAY_KIND or
                (item.display_metadata or {}).get("_branch_copy") or item.message_uid in inherited or
                (item.role, item.timestamp) in inherited):
            if shown.message_uid:
                excluded.add(shown.message_uid)
            continue
        row = {"role": item.role, "_row_id": shown.id, "message_uid": item.message_uid}
        if item.role == "assistant":
            calls = [c for c in item.tool_calls or () if _tool_call_parts(c)[1] == "clarify"]
            if not calls:
                continue
            pending.update(_tool_call_parts(c)[0] for c in calls)
            row["tool_calls"] = calls
        elif item.role == "tool" and item.tool_call_id in pending:
            pending.remove(item.tool_call_id)
            row.update(tool_call_id=item.tool_call_id, content=item.content)
        elif item.role == "user":
            row.update(content=item.content, display_kind=item.display_kind, display_metadata=item.display_metadata)
        else:
            continue
        rows.append(row)
    return _History(store, sid, stamp, tuple(rows), frozenset(pending), frozenset(excluded), inherited)


def with_history(agent, live):
    store = getattr(agent, "persistence", None)
    sid = getattr(agent, "session_id", None)
    if store is None or not isinstance(sid, str) or not sid:
        return live
    with store.messages.read_snapshot() as snapshot:
        history = _read(agent, store, sid)
        if not snapshot():
            raise RuntimeError("approval history changed while reading")
    agent._approval_history = history
    # Insert persisted evidence up to each live anchor, then the unpublished
    # tail. Never match on text: independent identical replies are meaningful.
    rows = history.rows
    uids = {r["message_uid"]: i for i, r in enumerate(rows) if r["message_uid"]}
    ids = {r["_row_id"]: i for i, r in enumerate(rows)}
    merged, cursor = [], 0
    current_uid = getattr(agent, "_current_turn_message_uid", None)
    current_tail = False
    for row in live:
        if not isinstance(row, dict):
            continue
        uid = row.get("message_uid")
        row_id = row.get("_row_id", row.get("id"))
        pos = uids.get(uid) if uid else ids.get(row_id)
        role = row.get("role")
        if role == "user":
            current_tail = bool(current_uid and uid == current_uid)
        copied = (uid in history.inherited or (role, row.get("timestamp")) in history.inherited or
                  (row.get("display_metadata") or {}).get("_branch_copy"))
        # An unknown UID cannot prove a pending write after destructive clear.
        # Trust only the host's active turn and the calls following its anchor.
        unknown = uid and pos is None and not current_tail
        if pos is not None or row_id is not None or row.get("_db_persisted") or uid in history.excluded or copied or unknown:
            # A stale published window is not an unpublished user reply.
            # Preserve only the window's non-authorizing tool arguments.
            if pos is not None and pos >= cursor:
                merged.extend(rows[cursor:pos + 1])
                cursor = pos + 1
            if row.get("role") == "assistant":
                other = [c for c in row.get("tool_calls") or () if _tool_call_parts(c)[1] != "clarify"]
                if other:
                    merged.append({"role": "assistant", "tool_calls": other})
            continue
        if row.get("role") == "user" and not row.get("_row_id"):
            merged.extend(rows[cursor:])
            cursor = len(rows)
        merged.append(row)
    merged.extend(rows[cursor:])
    return merged
