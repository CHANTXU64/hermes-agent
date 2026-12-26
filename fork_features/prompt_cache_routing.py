"""Fork policy for Codex logical cache scope and backend routing headers."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any


def resolve_codex_prompt_cache_scope(agent: Any, session_id: str | None) -> str | None:
    """Return the existing Fork logical scope without merging branch/delegate roots.

    Gateway routing keys survive physical session rotation. Non-gateway
    compression children reuse only the compression-lineage root. Known ordinary
    sessions return ``None`` so the transport retains its content-addressed key;
    unavailable lineage lookup falls back to the physical session id.
    """
    from agent.agent_init_session import agent_interface
    from agent.prompt_cache_scope import (
        compression_lineage, declared_conversation_scope_safe, is_fork_cache_scope, is_sibling_cache_scope,
    )

    # A detached same-model fork cannot redo the parent's DB lookups. Preserve
    # upstream content addressing for siblings, tagged forks and ordinary sessions.
    inherited = getattr(agent, "_inherited_cache_scope", None)
    if isinstance(inherited, str) and inherited:
        if is_sibling_cache_scope(inherited) or is_fork_cache_scope(inherited):
            return None
        if inherited == session_id:
            return getattr(agent, "_inherited_codex_physical_scope", None)
        return inherited

    # The upstream resolver ties the gateway key to its source and durable
    # generation, and rejects explicit fork children and failed DB checks.
    if getattr(agent, "_gateway_session_key", None):
        declared = declared_conversation_scope_safe(agent)
        if declared:
            return declared

    original = str(session_id or "").strip()
    if not original:
        return None

    db = getattr(agent, "_session_db", None)
    try:
        lineage = compression_lineage(original, db, persistence=agent_interface(agent))
    except Exception:
        return original
    if lineage is None:
        return original

    if (
        isinstance(lineage, list)
        and len(lineage) > 1
        and original in lineage
        and isinstance(lineage[0], str)
        and lineage[0]
    ):
        return lineage[0]
    return None


def _first_bounded_key(
    bound_key: Callable[[Any], str | None],
    *values: Any,
) -> str | None:
    for value in values:
        key = bound_key(value)
        if key:
            return key
    return None


def apply_codex_backend_cache_routing(
    kwargs: Mapping[str, Any],
    *,
    session_id: str,
    request_overrides: Mapping[str, Any] | None,
    fallback_cache_key: Any,
    bound_key: Callable[[Any], str | None],
) -> dict[str, Any]:
    """Return Codex kwargs whose body and HTTP headers share one bounded key.

    Explicit top-level overrides win over their ``extra_body`` spelling. Invalid
    values cannot shadow a later valid key. The duplicate body field is removed
    before SDK merging, and the obsolete ``session-id`` header is never emitted.
    """
    routed = dict(kwargs)
    existing_extra_body = routed.get("extra_body")
    extra_body_cache_key = None
    if isinstance(existing_extra_body, dict):
        copied_extra_body = dict(existing_extra_body)
        extra_body_cache_key = copied_extra_body.pop("prompt_cache_key", None)
        if copied_extra_body:
            routed["extra_body"] = copied_extra_body
        else:
            routed.pop("extra_body", None)

    override_cache_key = None
    override_extra_body_cache_key = None
    if isinstance(request_overrides, Mapping):
        override_cache_key = request_overrides.get("prompt_cache_key")
        override_extra_body = request_overrides.get("extra_body")
        if isinstance(override_extra_body, Mapping):
            override_extra_body_cache_key = override_extra_body.get(
                "prompt_cache_key"
            )

    final_cache_key = _first_bounded_key(
        bound_key,
        override_cache_key,
        override_extra_body_cache_key,
        extra_body_cache_key,
        routed.get("prompt_cache_key"),
        fallback_cache_key,
    )
    if final_cache_key:
        routed["prompt_cache_key"] = final_cache_key
    else:
        routed.pop("prompt_cache_key", None)

    existing_extra_headers = routed.get("extra_headers")
    merged_extra_headers: dict[str, str] = {}
    if isinstance(existing_extra_headers, dict):
        merged_extra_headers.update(
            {
                str(key): str(value)
                for key, value in existing_extra_headers.items()
                if key and value is not None and str(key).lower() not in {
                    "session-id", "session_id", "thread-id", "x-client-request-id",
                }
            }
        )

    if session_id:
        merged_extra_headers["session_id"] = session_id
    if final_cache_key:
        merged_extra_headers["thread-id"] = final_cache_key
        merged_extra_headers["x-client-request-id"] = final_cache_key
    if merged_extra_headers:
        routed["extra_headers"] = merged_extra_headers
    else:
        routed.pop("extra_headers", None)
    return routed


def reconcile_codex_wire_routing(agent: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Keep cache headers coherent even when middleware or Relay changes the key."""
    from agent.codex_responses_adapter import classify_responses_route
    from agent.prompt_cache_scope import is_sibling_cache_scope
    from agent.transports.codex import _bounded_prompt_cache_key

    is_codex, is_xai, endpoint = classify_responses_route(agent)
    if not is_codex or is_xai or not endpoint.prompt_cache_key:
        return kwargs
    headers = kwargs.get("extra_headers")
    headers = headers if isinstance(headers, dict) else {}
    sid = getattr(agent, "session_id", None)
    inherited = getattr(agent, "_inherited_cache_scope", None)
    if sid and is_sibling_cache_scope(inherited) and headers.get("session_id") == inherited:
        sid = inherited
    if not isinstance(sid, str) or not sid:
        return kwargs
    return apply_codex_backend_cache_routing(
        kwargs, session_id=sid, request_overrides=kwargs,
        fallback_cache_key=headers.get("x-client-request-id"),
        bound_key=lambda value: _bounded_prompt_cache_key(value) if isinstance(value, str) else None,
    )
