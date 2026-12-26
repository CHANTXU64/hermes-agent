"""Attempt-scoped observer for the final provider SDK request.

Hermes carries contextvars into request workers. Close the observer when the
caller leaves so late/retired workers cannot replace another attempt's state.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import logging
from threading import Lock
from typing import Any, Callable

from . import compression_request_fork_enabled, freeze_request_for_compression
from .manual import remember_manual_request
from .prepared_request import build_adopt_rematerializer

logger = logging.getLogger(__name__)
_observer: ContextVar[tuple[Any, Callable] | None] = ContextVar('request_fork_wire_observer', default=None)


@contextmanager
def observe_attempt(agent, callback):
    lock = Lock()
    active = True

    def observe(body):
        with lock:
            if active:
                try:
                    callback(body)
                except Exception:
                    # A best-effort capture must never block the provider request.
                    logger.warning("Physical request observer failed")

    token = _observer.set((agent, observe))
    try:
        yield
    finally:
        with lock:
            active = False
        _observer.reset(token)


def physical_observer(agent):
    bound = _observer.get()
    return bound[1] if bound is not None and bound[0] is agent else None


def observe_physical_request(agent, body):
    callback = physical_observer(agent)
    if callback is not None:
        callback(body)


def fork_arguments(agent, frozen, messages, current_turn_user_idx):
    if frozen is None:
        return {}
    from agent.conversation_loop import _canonicalize_api_tool_calls

    try:
        rematerialize = build_adopt_rematerializer(
            agent, prepared_request=frozen, original_messages=messages,
            current_turn_user_idx=current_turn_user_idx,
            canonicalize_tool_calls=_canonicalize_api_tool_calls,
        )
    except Exception:
        logger.warning('Could not prepare request fork adoption', exc_info=True)
        rematerialize = None
    return {'request_fork': frozen, 'request_fork_rematerializer': rematerialize}


def capture_wire(agent, body, capture):
    # Relay / transport retries may send a different body on each attempt.
    capture.clear()
    try:
        frozen = freeze_request_for_compression(agent, body, fidelity='failed_wire')
        if frozen is not None:
            capture['request_fork'] = frozen
    except Exception:
        logger.warning('Could not freeze physical provider request', exc_info=True)


def retain_for_manual(agent, capture, messages):
    try:
        remember_manual_request(agent, capture.get('request_fork'), messages)
    except Exception:
        logger.warning('Could not retain manual request fork', exc_info=True)


def _route(agent):
    return tuple(getattr(agent, field, None) for field in ('api_mode', 'provider', 'model', 'base_url'))


def defer_until_prepared(agent, trigger, tokens):
    if not compression_request_fork_enabled(agent):
        return False
    agent._compression_request_fork_pending = (_route(agent), trigger, tokens)
    return True


def take_deferred_trigger(agent):
    pending = getattr(agent, '_compression_request_fork_pending', None)
    agent._compression_request_fork_pending = None
    if isinstance(pending, tuple) and len(pending) == 3 and pending[0] == _route(agent):
        return pending[1:]
    return None


def prepared_fork_arguments(agent, *, messages, current_turn_user_idx, **request_context):
    """Render the same native payload as the turn, without dispatch accounting."""
    if not compression_request_fork_enabled(agent):
        return {}
    from agent.turn_api_request import build_request_payload

    try:
        payload = build_request_payload(agent, **request_context, snapshot_only=True)
        frozen = freeze_request_for_compression(agent, payload.api_kwargs, fidelity='prepared_parent')
        return fork_arguments(agent, frozen, messages, current_turn_user_idx)
    except Exception:
        logger.debug('Prepared request fork unavailable; continuing normal compaction', exc_info=True)
        return {}
