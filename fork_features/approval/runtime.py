"""Concrete I/O adapters for the Fork approval policy.

This module owns bounded script reads, official auxiliary-client invocation
and current policy construction.
No import of tools.approval: terminal and execute_code use these adapters directly.
"""
from __future__ import annotations
import logging
import os
import time
from typing import Any, Optional

from fork_features.approval.policy import MAX_SCRIPT_BYTES, ApprovalPolicy, SmartApprovalResult, get_smart_approval_context

logger = logging.getLogger("tools.approval")
_EVIDENCE_TIMEOUT = 5


def call_approval_llm(**kwargs: Any) -> Any:
    """Call the structured guardian with an explicit bounded timeout."""
    from agent.auxiliary_client import _get_task_timeout, call_llm
    from approval.smart import _verdict_reasoning

    timeout = _get_task_timeout("approval")
    kwargs.setdefault("timeout", timeout)
    kwargs.setdefault("task", "approval")
    kwargs.setdefault("temperature", 0)
    kwargs.setdefault("max_tokens", 256)
    if "reasoning_config" not in kwargs:
        kwargs["reasoning_config"] = _verdict_reasoning()
    started = time.monotonic()
    logger.debug("Smart approvals: assessing structured risk (timeout=%ss)", timeout)
    try:
        result = call_llm(**kwargs)
    except Exception as exc:
        logger.warning(
            "Smart approvals: structured LLM call failed after %.1fs (%s: %s)",
            time.monotonic() - started,
            type(exc).__name__,
            exc,
        )
        raise
    logger.debug(
        "Smart approvals: structured LLM call completed in %.1fs",
        time.monotonic() - started,
    )
    return result


def language_prefers_chinese() -> bool:
    from agent.i18n import get_language

    return str(get_language() or "") in {"zh", "zh-hant"}


def read_local_script(path: str) -> Optional[str]:
    """Return a bounded local source prefix for Smart Approval evidence."""
    try:
        real_path = os.path.realpath(path)
        if not os.path.isfile(real_path):
            return None
        with open(real_path, "rb") as handle:
            data = handle.read(MAX_SCRIPT_BYTES + 1)
        return data.decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return None


def read_remote_script(env: Any, path: str) -> Optional[str]:
    """Return a bounded source prefix from the backend that will execute it."""
    if env is None:
        return None
    try:
        import shlex

        # Pin cwd so the read does not advance the backend's conversation cwd.
        quoted = shlex.quote(path)
        result = env.execute(f"test -f {quoted} && head -c {MAX_SCRIPT_BYTES + 1} < {quoted}",
                             cwd="/", timeout=_EVIDENCE_TIMEOUT)
        if result.get("returncode", -1) != 0:
            return None
        output = result.get("output", "")
        if not isinstance(output, str) or "\x00" in output:
            return None
        return output
    except Exception:
        return None


def build_policy(*, for_review: bool = False) -> ApprovalPolicy:
    """Bind current Host capabilities to the concrete Fork policy facade."""
    from agent.i18n import get_language
    from approval.smart import _get_smart_policy, _strip_shell_comments

    return ApprovalPolicy(
        approval_context=get_smart_approval_context(),
        interface_language=str(get_language() or ""),
        operator_policy=_get_smart_policy() if for_review else "",
        strip_shell_comments=_strip_shell_comments,
        call_llm=call_approval_llm,
    )


def collect_evidence(action, *, cwd, read_script, source_kind="shell", remote=False):
    return build_policy().collect_script_evidence(
        action, cwd=cwd, read_script=read_script, source_kind=source_kind, remote=remote,
    )


def review_action(action, description, *, cwd=None, source_kind="shell", evidence=None) -> SmartApprovalResult:
    try:
        policy = build_policy(for_review=True)
        return policy.review(action, description, cwd=cwd, source_kind=source_kind, script_evidence=evidence)
    except Exception:
        logger.warning("Smart approvals: unable to prepare structured review; escalating", exc_info=True)
        reason = ("无法准备智能审批，请人工复核。" if language_prefers_chinese()
                  else "Could not prepare the smart review; user review is required.")
        return SmartApprovalResult("escalate", "high", "unclear", reason)


def format_review(review: SmartApprovalResult) -> str:
    return build_policy().format_review(review)
