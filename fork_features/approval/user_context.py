"""Approve-only projection of typed text from the host's model-facing rows."""
from agent.compaction.conversation_compression_scaffolding import (
    _strip_stale_todo_snapshot,
    is_user_role_scaffolding,
)
from agent.message_metadata import typed_ask_text
from session_rules.timestamps import strip_leading_timestamp_prefixes
from session_rules.turns import extract_user_instruction_from_skill_message, user_row_provenance

from .policy import build_smart_approval_context

# Legacy rows written before the current producer provenance tags.
_LEGACY_NOTICES = (
    "[IMPORTANT: Watch patterns disabled for process ",
    "[Current user objective preserved from compacted history]",
    "[Session Arc Summary (", "[Recent Summary (", "[Durable Summary (", "[Depth-",
    "[ASYNC DELEGATION", "[Session was just handed off from CLI (",
)


def _authored_text(row: dict) -> str:
    verdict = user_row_provenance(row, for_task=True)
    if verdict.is_synthetic or verdict.is_summary:
        return ""
    # The host stamps the ask before appending multimodal plugin and gateway
    # notes. An image-only turn has an empty stamp, not a missing one.
    ask = typed_ask_text(row)
    authored = verdict.human_text if ask is None else ask
    text = strip_leading_timestamp_prefixes(authored).replace("\r\n", "\n").strip()
    while text:
        if text.startswith(_LEGACY_NOTICES):
            return ""
        if text.startswith(("[IMPORTANT: The user has invoked the ", '[IMPORTANT: The "')):
            return extract_user_instruction_from_skill_message(text) or ""
        if text.startswith("[Note: model was just switched from "):
            delimiter = "Adjust your self-identification accordingly.]"
        elif text.startswith("[Thread context — prior messages in this thread "):
            delimiter = "[End of thread context]"
        elif text.startswith(("[Replying to: ", "[Replying to your previous message: ",
                              "[IMPORTANT: You are running as a scheduled cron job. DELIVERY: ")):
            delimiter = "]\n\n"
        elif text.startswith(("## Script Output\n", "## Script Error\n", "## Output from job '")):
            _, marker, rest = text.partition("```\n")
            if not marker:
                return ""
            text = rest
            delimiter = "\n```\n\n"
        else:
            return text
        _, marker, tail = text.partition(delimiter)
        if not marker:
            return ""
        text = tail.lstrip()
    return ""


def build_context(messages: list) -> dict:
    return build_smart_approval_context(
        messages,
        is_real_user_message=lambda row: not is_user_role_scaffolding(row),
        real_user_message_text=_authored_text,
        strip_stale_todo_snapshot=_strip_stale_todo_snapshot,
    )
