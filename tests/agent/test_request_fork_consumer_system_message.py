"""Request-fork compression consumer must pass the turn's ORIGINAL ``system_message``.

``run_preflight_gate`` consumes a deferred request-fork compression. It must hand
``_compress_context`` the caller's raw ``system_message`` (the ephemeral prompt addition), never
the fully assembled ``active_system_prompt``: the commit boundary rebuilds the prompt as
``stable + system_message + volatile``, so feeding the assembled prompt back in nests a complete
copy of the previous prompt inside the new one, one more layer per compression.
"""
import types
import unittest

from unittest.mock import patch

from agent.conversation_compression import _rebuild_system_prompt_at_boundary
from agent.turn_preflight_gate import run_preflight_gate


class _StopAtCompression(BaseException):
    """Stop after observing the arguments, before admission bookkeeping."""


def _run_consumer_branch(*, system_message, active_system_prompt, compress):
    """Exercise the real deferred preflight path, including its request-fork switch."""
    frozen = object()
    messages = [{"role": "user", "content": "first"}, {"role": "assistant", "content": "ok"},
                {"role": "user", "content": "next"}]

    def receive(messages, addition, **kwargs):
        assert kwargs["request_fork"] is frozen
        compress(messages, addition, **kwargs)
        raise _StopAtCompression

    agent = types.SimpleNamespace(
        _compression_request_fork_pending=((None, None, "test-model", None), "pre_api", 150),
        _compress_context=receive, compression_enabled=True, model="test-model",
        context_compressor=types.SimpleNamespace(threshold_tokens=100, context_length=200,
                                                should_compress=lambda pressure: False),
        _emit_status=lambda *_: None,
    )
    with (
        patch("agent.turn_preflight.ensure_compression_feasibility_checked"),
        patch("agent.turn_preflight._relief_before_summary", return_value=None),
        patch("fork_features.request_fork.wire.prepared_fork_arguments", return_value={"request_fork": frozen}),
    ):
        try:
            run_preflight_gate(
                agent, request_pressure_tokens=150, _moa_prepared_request=None,
                pending_moa_prepared_request=None, messages=messages, api_messages=list(messages),
                system_message=system_message, user_message="next", active_system_prompt=active_system_prompt,
                conversation_history=messages[:2], api_call_count=1, compression_attempts=0,
                max_compression_attempts=3, effective_task_id="task", final_response=None, failed=False,
                _turn_exit_reason=None, _compression_timeout_exhausted=False,
                _preflight_compression_blocked=False, _provider_overflow_recovery_pending=False,
                _last_preflight_pressure=None, turn_compaction_guard=None, current_turn_user_idx=2,
            )
        except _StopAtCompression:
            return
    raise AssertionError("the deferred request never reached the compressor")


class RequestForkConsumerSystemMessageTests(unittest.TestCase):
    def _received_system_message(self, *, system_message, active_system_prompt):
        seen = {}

        def compress(messages, passed_system_message, **kwargs):
            seen["system_message"] = passed_system_message
            return messages, "REBUILT"

        _run_consumer_branch(
            system_message=system_message, active_system_prompt=active_system_prompt, compress=compress,
        )
        return seen["system_message"]

    def test_turn_without_ephemeral_prompt_passes_none_not_assembled_prompt(self):
        received = self._received_system_message(
            system_message=None, active_system_prompt="ASSEMBLED PROMPT stable+volatile",
        )
        self.assertIsNone(received)

    def test_turn_ephemeral_prompt_is_passed_through_unchanged(self):
        received = self._received_system_message(
            system_message="EPHEMERAL ADDITION", active_system_prompt="ASSEMBLED PROMPT stable+volatile",
        )
        self.assertEqual(received, "EPHEMERAL ADDITION")

    def test_repeated_compression_boundaries_keep_the_prompt_stable(self):
        """What the consumer hands over is what the commit boundary rebuilds from."""
        marker = "# Hermes Agent Persona"
        rebuilt_prompts = []

        class _Agent:
            _cached_system_prompt = None
            _cached_system_prompt_static = None
            session_id = "session"
            tools = None
            valid_tool_names = frozenset()
            _use_prompt_caching = False

            def _invalidate_system_prompt(self):
                self._cached_system_prompt = None

            def _build_system_prompt(self, system_message=None):
                parts = [marker + " stable"]
                if system_message is not None:
                    parts.append(system_message)
                parts.append("## Skills volatile")
                return "\n\n".join(parts)

        agent = _Agent()
        agent._cached_system_prompt = agent._build_system_prompt(None)
        state_prompt = agent._cached_system_prompt

        for _ in range(3):
            holder = {}

            def commit_boundary(messages, passed_system_message, **kwargs):
                holder["prompt"] = _rebuild_system_prompt_at_boundary(agent, passed_system_message)
                return messages, holder["prompt"]

            _run_consumer_branch(system_message=None, active_system_prompt=state_prompt, compress=commit_boundary)
            state_prompt = holder["prompt"]
            rebuilt_prompts.append(state_prompt)

        for prompt in rebuilt_prompts:
            self.assertEqual(prompt.count(marker), 1, "prompt nested a copy of the previous prompt")
        self.assertEqual(len(set(rebuilt_prompts)), 1, "prompt changed across repeated compressions")


if __name__ == "__main__":
    unittest.main()
