# Local Modifications — Hermes Agent Fork

Purpose: track deviations from upstream `NousResearch/hermes-agent` so future
upstream merges do not accidentally delete active fork behavior.

Repository:

- Fork: https://github.com/CHANTXU64/hermes-agent
- Upstream: https://github.com/NousResearch/hermes-agent

This file is an audit and merge guide. It is not a blind rule to keep every old
fork change forever. Historical entries marked as reverted must not be revived
unless the user explicitly asks for them.

## Merge rules for AI agents

Before resolving conflicts, read this file and verify the current code with
`git diff`, `git log`, and direct file inspection.

Rules:

- Preserve active fork-only behavior listed under **Active modifications**.
- Do not preserve historical reverted behavior unless explicitly requested.
- In conflicts, keep upstream additions unless they break an active fork feature.
- Never use `-X ours` or `-X theirs` as a substitute for reading conflicts.
- If a file is listed here but no longer exists in code, treat this document as
  audit evidence, not proof that the feature is still active.
- `docs/LOCAL_MODIFICATIONS.md` is the correct path of this document.

Validation after a merge:

- Run focused tests for touched fork features where feasible.
- Compare failures against upstream baseline before blaming fork code.
- Use `fork_failures - upstream_failures` for CI triage.
- Attribute failures with `git diff`, `git blame`, and `git log` before fixing.

## Active modifications

### Auxiliary Codex credential model scope

Retirement decision: The user retired this Codex model-scoped credential/cache patch during the current upstream sync. Use official selection and cache behavior; do not revive this historical contract. The separate provider-reported-model forwarding remains owned by the external-API integration. Source adoption is staged in the isolated candidate; behavior acceptance and deployment are still pending.

- ID: `auxiliary-codex-credential-model-scope`
Status: obsolete
- Depends on: none
- Source boundary: logical-only (existing auxiliary routing and credential-pool seams)

Files / touchpoints:
- `agent/auxiliary_client.py` — normalize Codex models before pooled selection/peeks and wire construction; bind cached transports to their actual credential and endpoint.
- `agent/credential_pool.py` — optional model-scoped, non-selecting `peek`.
- `tests/agent/test_auxiliary_codex_model_scope.py` — real-pool routing and cache regression cases.
- `tests/agent/test_auxiliary_auto_model_scope.py` — auto override/inheritance, provider/model aliases, fast/MoA routes and unavailable-main fallback credential/cache/wire boundaries.
- `tests/agent/test_auxiliary_codex_scope_review.py` — independent multi-account/alias regressions, interleaved sync/async selection, concurrent round-robin builds and rotation/route boundaries.
- `tests/agent/test_auxiliary_client.py` — existing pooled-client fixtures assert model forwarding.
- `tests/agent/test_codex_cloudflare_headers.py`, `tests/agent/test_codex_usage_attribution.py`, `tests/plugins/image_gen/test_openai_codex_provider.py` — existing header/wire/model-less caller fixtures accept the optional model argument; original behavioral assertions remain.

Intent / invariants:
- A restriction on one model must not hide a pooled account from an unrelated Codex auxiliary model. Adapted, raw, cached and configured-fallback Codex entry points share the same model-aware credential resolver.
- Model-aware peeks reject a current account when it is restricted for the requested model. Peeks are lookup hints, not proof of which account construction selects: Codex cache storage uses a secret-safe digest of the actual client's token and effective endpoint, not a later peek. Peeks do not advance selection order or request counts.
- Supported Codex aliases use the existing provider model normalizer for credential eligibility, cache model identity and the request model. No new model-name rules or model-specific exceptions are introduced.
- Auto applies its compatible override before Codex credential selection, after fast-model/MoA substitution, including configured fallback routes. Preserve the existing slash-override guard (a slash-bearing override is dropped for a bare resolved default), no-override inheritance, provider/fallback order and the missing-main-model gate.
- Auto Codex cache lookup uses that effective model; storage retains the actual credential/endpoint and resolved model. A Codex fallback must not be reused behind an unrelated main-provider hint; such lookups may re-resolve the configured chain rather than reuse an unsafe cached client.
- Keep credential-wide failures, requested-model restrictions, endpoint/key pairing and legacy singleton fallback policy. No model allowlist, cooldown clearing, credential/config rewrite, or change to model-less diagnostics is introduced.
- This does not redesign other providers' model discovery or their provider-specific authentication policy. The separate Hindsight plugin owns its explicit fallback exception boundary.

Merge decision:
- Preserve when: upstream auxiliary Codex selection or credential caching still loses model scope.
- Drop when: an upstream equivalent passes the real-pool, cache and entry-point regressions.
- Ask user when: changing account restrictions, routing defaults, credential fallback policy or provider discovery.

Verification:
```bash
scripts/run_tests.sh tests/agent/test_auxiliary_codex_model_scope.py tests/agent/test_auxiliary_codex_scope_review.py tests/agent/test_auxiliary_auto_model_scope.py tests/agent/test_auxiliary_main_first.py tests/agent/test_auxiliary_auto_never_guesses_provider.py tests/agent/test_auxiliary_client.py tests/agent/test_auxiliary_client_cache_follows_credential.py tests/agent/test_auxiliary_runtime_cache_key.py tests/agent/test_credential_pool.py tests/agent/test_codex_cloudflare_headers.py tests/agent/test_codex_usage_attribution.py tests/plugins/image_gen/test_openai_codex_provider.py
```

- Upstream status: fork-only
- Last validated: upstream `8172ebab6b4f11a42f5b3ab17bb625b78d2f57df`; working-tree change based on Fork `0b7f30defe6438fdc7b8ddc29dc8da2f0ceb56e2`.
- Feature docs: none — behavior tests and inline comments specify this bounded correction; events are in `docs/chantxu64/auxiliary-codex-credential-model-scope/changes.jsonl`.

### Subprocess dependency isolation across PM updates

- ID: `subprocess-runtime-isolation`
- Status: active
- Depends on: none
- Source boundary: logical-only (existing PM activation and child-environment seams)

Files / touchpoints:
- `pm/environments.py` — record dependency paths actually activated by this process, scoped to the checkout.
- `tools/environments/local_pythonpath.py` — strip activated dependencies as well as the current selection from external child environments.
- `tools/code_execution_env.py` — preserve inherited boot dependencies when the code child uses the same interpreter; do not inject an unactivated generation.
- `tests/tools/test_pythonpath_generation_rollover.py` — generation rollover, path preservation, launcher variants and real spawned-child imports.

Intent / invariants:
- A long-lived Gateway must not leak its previous PM generation into external Python children after another process publishes an update. Preserve unrelated user paths, order, duplicates and empty components; infer ownership from PM activation, not path-name or Python-version heuristics.
- Same-interpreter code execution must retain its inherited boot dependencies. No Profile-specific branch, credential-policy change, retain-command rewrite or runtime restart is part of this fix.
- Existing processes do not acquire the new activation record retroactively; they must load this code on a separately authorized restart before this protection applies.

Merge decision:
- Preserve when: upstream cleanup only recognizes the current on-disk generation.
- Drop when: an upstream replacement satisfies the rollover and same-interpreter contracts and is accepted by the user.
- Ask user when: upstream changes dependency activation ownership or child-interpreter selection semantics.

Verification:
```bash
scripts/run_tests.sh tests/tools/test_pythonpath_generation_rollover.py tests/tools/test_local_env_blocklist.py tests/tools/test_build_subprocess_env.py tests/tools/test_hermes_subprocess_env.py tests/tools/test_code_execution.py tests/tools/test_code_execution_pm_runtime.py tests/pm/test_runtime_selection.py tests/fork/test_gateway_quick_command_session_env.py
```

- Upstream status: fork-only
- Last validated: inspected upstream `73162b00eefde3794bed0afb53d84a19c0eed230`; Fork base `506318777b838e09bbbfe0d7618f601b385e0ea0` plus working changes. Focused 17-file suite: 242 passed, 7 platform skips; no full-suite or live-service validation. Installed-dependency contrast: both old generations fail before / pass after; current generation and same-interpreter children pass.
- Feature docs: none — small existing-boundary patch; change and verification record: `docs/CHANTXU64/subprocess-runtime-isolation/changes.jsonl`.

### Langfuse per-request Fast evidence and native timing

Retirement decision: The user retired the custom Langfuse Fast, TTFT and latency/rate extension and the checkpoint service-level evidence log. Restore the official Langfuse plugin and observer behavior; do not revive this historical contract. Actual checkpoint Fast eligibility and requests remain unchanged. Source adoption is staged in the isolated candidate; behavior acceptance and deployment are still pending.

- ID: `langfuse-request-telemetry`
Status: obsolete
- Depends on: none
- Source boundary: logical-only

Files / touchpoints:
- `agent/request_telemetry.py` — backend-neutral service-level extraction and stream-content classification.
- `agent/api_request_hooks.py`, `agent/turn_api_request.py`, `agent/turn_response_intake.py` — additive observer fields independent of capped content payloads; first-token timestamp reset and forwarding.
- `agent/turn_api_call.py` — existing physical-request callback captures final service parameters after execution middleware; success/error hooks reconcile prepared values to sent values.
- `agent/codex_runtime.py`, `agent/chat_completion_helpers.py` — preserve streamed response tiers and distinguish content timing from transport liveness.
- External `langfuse` plugin — generation parameters, request/response evidence, native completion/end timestamps and user-facing semantics. The consumer is maintained outside the core tree; profile activation is separate from source migration.
- `tests/agent/test_request_telemetry.py` — core hook/stream/retry contracts. External plugin tests `test_langfuse_request_telemetry.py` and `test_langfuse_sdk_telemetry.py` preserve consumer and real-SDK export coverage.

Intent / invariants:
- Existing LLM generations expose per-request Fast intent separately from provider-reported service tier/speed. Unknown remains null; never infer response priority from the request, model name or static configuration. Extra-body overrides retain SDK precedence. Large payload truncation and metadata-only capture must not lose this evidence.
- Preserve Responses and Chat Completions response tiers through stream assembly; read Anthropic speed from provider usage when present. Report first generated content separately from the existing first network event. Reset it per API attempt and Codex reconnect. Do not alter prompts, API behavior, usage/cost accounting, retry policy or opt-in tracing.
- Use Langfuse native TTFT and output Tokens/second, with end timestamp excluding post-response processing. Native Tokens/second includes initial wait; no input-rate or custom decode-rate metric. Missing TTFT stays absent. Existing transport-internal reconnect and auxiliary coverage boundaries remain unchanged.

Merge decision:
- Preserve when: upstream loses service evidence during stream assembly/content truncation or does not bridge it and content timing to Langfuse.
- Drop when: upstream behavior passes these contracts and the user accepts replacing the Fork implementation.
- Ask user when: upstream changes generation/physical-attempt identity or speed metric semantics.

Verification:
```bash
scripts/run_tests.sh tests/agent/test_request_telemetry.py tests/agent/test_first_chunk_at_hook.py tests/agent/test_codex_first_event_timing.py tests/agent/test_streaming.py
# Separately, from the customized external Langfuse plugin: run its complete
# tests directory with Hermes on PYTHONPATH and Langfuse SDK 4 installed.
# The SDK boundary uses local fixture HTTP + in-memory OTEL; no external calls.
```

- Upstream status: fork-only
- Last validated: local upstream ref `a28a5d03a9fa60418db5f44f3436fa2aa029c8f2`; Fork base `5a8999a6c9985455bbbd22c482d1506fb597ab26` plus working changes. No upstream merge, commit, push or service restart.
- Feature docs: external Langfuse plugin README; change evidence: `docs/CHANTXU64/langfuse-request-telemetry/changes.jsonl`.

### Fixed-clock session heartbeats and incremental inbox scanner

- ID: `daily-session-heartbeat`
- Status: active
- Depends on: none (uses upstream heartbeat persistence, ownership and adapter admission)
- Source boundary: logical-only

Files / touchpoints:
- `fork_features/daily_heartbeat.py` — Fork wall-clock validation, next occurrence, shared daily-command parser.
- `hermes_cli/heartbeat.py` — native state serialization, due/status calculation and manager daily setter; existing interval mode remains valid.
- `gateway/slash_commands_goals.py`, `hermes_cli/cli_commands_mixin.py` — thin command entry points; existing pollers own scheduling and session execution.
- `scripts/todo_file_watch.py` — standalone local inbox discovery/acknowledgement, no scheduler or model; writes state outside business files.
- `tests/fork/test_daily_heartbeat.py`, `tests/fork/test_todo_file_watch.py` — behaviour and real temporary storage/adapter tests.

Intent / invariants:
- `/heartbeat daily HH:MM,HH:MM IANA-timezone <prompt>` runs at named local times in the original session/model; it is not an isolated judge or a cron delivery. Dates/timezones are independent of host TZ. Repeated identical active setup preserves timing; pause/resume reanchors; missed ticks coalesce. Existing reset/suspend/compression ownership rules remain authoritative.
- `/heartbeat weekly <Mon-Fri times> <Sat-Sun times> IANA-timezone <prompt>` uses separate weekday/weekend times without a holiday calendar or make-up-workday rules. Weekly mode does not replay a previous day's missed tick before today's first slot; same-day delayed ticks still coalesce under native idle-session admission.
- Daily/weekend fields must survive JSON reload and compression migration. Never use zero interval as a periodic fallback for daily state. Old interval-only state still loads and executes unchanged.
- Inbox initialization is explicit and idempotent. Only first-seen paths become pending, with local unchanged renames recognized; acknowledged ordinary edits are not new arrivals. Pending content changes invalidate old acknowledgement IDs. Discovery is not business completion: pending survives read/analysis/recording failure until an explicit durable record reference is provided. Missing/corrupt state never silently rebaselines. Ignore temporary files and symlinks; business files are never changed.
- Gateway/CLI text commands are the supported daily entry points; no Desktop daily-schedule editor or new external wake API is provided. Profile shortcuts and business prompt are deployment configuration, not global defaults.

Merge decision:
- Preserve when: upstream only supports elapsed intervals, or its replacement loses original-session execution, timezone, repeated-enable or pending/ack contracts.
- Drop when: an upstream replacement is behaviour-tested against these invariants and the user accepts it.
- Ask user when: upstream introduces a different schedule/session lifecycle or a second-model heartbeat design; PR #92656 only changes heartbeat model routing and is not equivalent.

Verification:
```bash
scripts/run_tests.sh tests/fork/test_daily_heartbeat.py tests/fork/test_todo_file_watch.py tests/hermes_cli/test_heartbeat.py tests/gateway/test_heartbeat_poller.py tests/gateway/test_heartbeat_watch_restore.py tests/gateway/test_heartbeat_execution_ownership.py tests/gateway/test_heartbeat_acceptance.py tests/gateway/test_heartbeat_session_boundaries.py tests/gateway/test_heartbeat_watch_lifecycle.py
```

- Upstream status: fork-only; related non-equivalent candidate https://github.com/NousResearch/hermes-agent/pull/92656
- Last validated: upstream inspected `2f21d29f4446134b51b7e6b1d2f515502bc0ae5e`; Fork base `694d9251cd17ece85cdb758c9adb64ea6434385b` plus working changes. Local validation only; running Gateway requires user-controlled restart.
- Feature docs: none — focused contracts and deployment-specific task instructions suffice.

### Auxiliary capacity 503/529 reaches the configured fallback chain

- ID: `auxiliary-capacity-5xx-fallback`
- Status: active
- Depends on: none (uses the existing auxiliary recovery ladder and candidate quarantine)
- Source boundary: logical-only

Files / touchpoints:
- `agent/auxiliary_client.py` — `_is_capacity_server_error` (status 503/529) plus one `_FALLBACK_REASONS` entry labelled `provider overloaded`; shared hotspot.
- `agent/auxiliary_health.py` — `provider overloaded` gets the short transient candidate quarantine.
- `tests/fork/test_auxiliary_capacity_5xx_fallback.py` — real local HTTP relay with a temporary `HERMES_HOME` config.

Intent / invariants:
- A relay (Sub2API) answers 503 "Service temporarily unavailable" when every account for a model is cooling down after an upstream 429. Approval and other auxiliary tasks with `auxiliary.<task>.fallback_chain` must use that chain after the same-provider transient retries (`auxiliary.transient_retries`) are spent, instead of escalating straight to the user.
- Only 503 and 529 qualify. 500/502/504 keep retry-then-raise by explicit user decision; do not widen to all 5xx.
- Existing explicit-provider gates are unchanged: with no task chain, only the existing main-agent net may run. Main conversation fallback is untouched.

Merge decision:
- Preserve when: the upstream auxiliary ladder still raises after transient retries on a 503/529.
- Drop when: upstream (its `auxiliary_error_policy.fallback_label` rewrite labels overloaded verdicts `provider overloaded`) is merged and the tests above still pass with this patch removed — but check that upstream does not also send 500/502/504 to the chain (it labels them `server error`); if it does, ask the user before accepting.
- Ask user when: upstream fallback admits additional 5xx statuses or changes the same-provider retry budget before fallback.

Verification:
```bash
scripts/run_tests.sh tests/fork/test_auxiliary_capacity_5xx_fallback.py tests/agent/test_auxiliary_fallback_multihop.py tests/agent/test_auxiliary_auth_rung_fallthrough.py
```

- Upstream status: partially upstreamed — upstream main `3c45ea7dfd` labels 503/529 `provider overloaded` and 500/502/504 `server error`, both fallback-eligible; the Fork keeps only the capacity pair.
- Last validated: upstream inspected `3c45ea7dfd`; Fork base `4997433aba` plus working changes. Running Gateway requires user-controlled restart.
- Feature docs: none — single-rung change.

### 1. Hindsight Chinese / Unicode support

Status: active in the external Hindsight plugin Fork (moved out of Hermes core 2026-09-24)

Date: 2026-04-20; contract isolated 2026-08-30; moved to plugin Fork 2026-09-24

Commit: `7428b0da`

Plugin moved out of core: upstream `4cbf862abe` deleted the bundled
`plugins/memory/hindsight/`. The provider now installs from the plugin Fork
`https://github.com/CHANTXU64/hindsight`, branch `chantxu64/hermes-fork`,
subdirectory `hindsight-integrations/hermes`, pinned commit
`702855c14e3bda42746d5cfc4a535acebeba0f98`, into
`$HERMES_HOME/plugins/hindsight` for each profile. Do not reinstall the
unmodified catalog version over it.

Plugin Fork files:

Paths are relative to `hindsight-integrations/hermes/`.

- `__init__.py` — production serializer
- `tests_hermes/test_fork_unicode_contract.py` — fork behavior contract

What changed:

- `json.dumps` in the Hindsight memory plugin uses `ensure_ascii=False`.
- Chinese and other Unicode text are stored/read as real characters instead of
  escaped `\uXXXX` sequences.
- The fork no longer carries a separate Unicode production implementation. A
  dedicated contract test observes the actual retain payload at the provider
  boundary instead of coupling this behavior to the retired manual-retain tests.

Why it matters:

- The user relies on Chinese memory content being readable and not escaped.
- Future merges must not silently restore ASCII-escaped Hindsight payloads.

Merge protection:

- Keep the dedicated contract test even when the production serializer moves.
- Verify the actual retain payload contains literal Chinese text and does not
  contain `\uXXXX`; keyword inspection alone is insufficient.
- Do not create a fork serializer, runtime hook, or release-time text patch for
  this one-line contract while the provider boundary satisfies it directly.

Verification:

```bash
# From the plugin Fork's hindsight-integrations/hermes directory:
HERMES_AGENT_ROOT=<hermes checkout> HERMES_HOME=<temp dir> \
  <hermes venv>/bin/python -m pytest tests_hermes/test_fork_unicode_contract.py -q -o 'addopts='
```

Production ownership: normal Hindsight provider path; fork ownership is the
Unicode behavior contract.

PM compatibility boundary: the companion plugin declares its remote client/launcher
requirements in `pyproject.toml` and prepares the complete dependency union through
Hermes PM. A prepared environment is distinct from activation in the running process;
report restart-needed rather than claiming that a running interpreter was upgraded.
The old-Hermes installation fallback remains available. This migration covers the
configured remote service only; full `local_embedded` server mode is not migrated or
claimed compatible. Memory data, service address and Profile configuration are unchanged.

### 4. Safe command rewrite for terminal tool

Retirement decision: The user retired automatic rm/cp/mv rewriting for local and SSH commands because the original model-reliability workaround is no longer needed. Use native commands and ordinary approval; do not revive this historical contract. Source adoption is staged in the isolated candidate; behavior acceptance and deployment are still pending.

Status: obsolete

Date: 2026-04-21

Commit: `5513a9b9`

Files:

- `tools/safe_cmd_rewrite.py`
- `tools/terminal_tool.py`
- `tests/fork/test_safe_cmd_rewrite.py`
- `pyproject.toml`

What changed:

- Terminal execution rewrites destructive local shell commands into safer
  alternatives:
  - `rm ...` becomes `trash ...`
  - `mv ...` becomes `gmv -b ...`
  - `cp ...` becomes `gcp -b ...`
- SSH terminal backend and explicit `ssh host ...` remote commands are also
  rewritten with the same safety contract as local terminal execution:
  `rm` becomes `trash`, `mv` becomes `gmv -b`, and `cp` becomes `gcp -b`.
- `docker exec ... <file-op>` inside SSH/remote commands is rewritten for file
  operations, while non-exec Docker subcommands such as `docker rm`,
  `docker rmi`, and `docker cp` are intentionally not rewritten.
- The implementation uses `bashlex` AST parsing when available.
- It handles common shell structures, wrappers, env prefixes, and option
  separators.
- It intentionally ignores non-target cases such as `git rm`, quoted strings,
  comments, `find -delete`, `rsync --delete`, and words containing `rm`.
- Sandbox backends skip rewriting.

Why it matters:

- This is a user safety feature. A merge must not remove it accidentally.
- The behavior lives at the terminal tool execution layer, not in prompts.

Merge protection:

- Preserve the import and call path from `tools/terminal_tool.py` into
  `tools/safe_cmd_rewrite.py`.
- Preserve `bashlex` in `pyproject.toml` unless replaced by an equivalent parser.
- Run `tests/fork/test_safe_cmd_rewrite.py` after resolving conflicts touching
  terminal execution.

Upstream status: fork-only.

### 5. Local modifications document

Date: 2026-04-21

Commit: `f75fe530`

Files:

- `docs/LOCAL_MODIFICATIONS.md`

What changed:

- Added this document to record fork deviations from upstream.

Why it matters:

- Future merge agents need a concise map of which fork behaviors are active,
  which are historical, and which must not be deleted during conflict handling.

Merge protection:

- Keep this file at `docs/LOCAL_MODIFICATIONS.md`.
- Do not report it as missing by checking the repository root.
- Update it whenever fork-only code behavior changes.

Upstream status: fork-only documentation.

### 6. Disable newly bundled skills by default when configured

Status: policy extracted to `fork_features` (2026-08-30)

Date: 2026-05-09; boundary refactored 2026-08-30

Files:

- `hermes_cli/update_cmd_maint.py` — `hermes update` reports the `auto_disabled` set (count line
  plus the named list) so a silently disabled new skill stays visible.
- `fork_features/bundled_skills_policy.py` — fork-owned policy
- `tools/skills_sync.py` — one post-copy call and result handoff
- `hermes_cli/update_cmd.py` — reports the generic `auto_disabled` result
- `tests/fork/test_bundled_skills_policy.py`
- `tests/fork/test_skills_auto_disable.py`
- `docs/LOCAL_MODIFICATIONS.md`

What changed:

- `skills.auto_enable_new_bundled` remains an optional config with default
  behavior `true` when absent.
- When set to `false`, newly discovered bundled skills are still copied into
  `~/.hermes/skills/` and recorded in `.bundled_manifest`, but their names are
  appended to `skills.disabled` during that first sync.
- Existing bundled skills, updated bundled skills, user-modified bundled skills,
  user-deleted bundled skills, hub-installed skills, and user-created skills are
  left alone.
- `hermes update` output reports when new bundled skills were disabled by this
  config.
- The config decision and write now live in the fork-owned policy module.
  `tools/skills_sync.py` passes only the names copied in the current sync through
  one thin post-copy seam, so installs, updates, gateway startup, and named
  profile syncs retain identical behavior.

Why it matters:

- The user does not want Hermes updates to silently enable newly shipped skills
  such as Kanban skills.
- Copying while disabling preserves discoverability and manifest tracking without
  injecting new instructions into normal skill discovery.

Merge protection:

- Preserve the default `true` behavior for upstream compatibility.
- Preserve the `false` behavior that only disables skills in `result["copied"]`;
  do not disable all bundled skills or re-disable skills the user already chose
  to enable.
- Keep policy logic out of `tools/skills_sync.py`; that upstream synchronizer may
  collect copied names, call the fork policy once, and return its result only.
- Run the fork policy and integration tests after conflicts touching skill sync,
  config persistence, profile seeding, or update reporting.

Verification:

```bash
./venv/bin/python -m pytest tests/fork/test_bundled_skills_policy.py tests/fork/test_skills_auto_disable.py tests/tools/test_skills_sync.py -q -o 'addopts='
```

Upstream status: fork-only.

### 8. Hindsight synchronous cache-miss recall

Date: 2026-05-22; cache lifecycle boundary migrated 2026-08-30; provider side
moved to the external plugin Fork 2026-09-24 (see entry 1 for source and pin)

Files:

- `agent/memory_manager.py`
- `agent/memory_provider.py`
- `hermes_state.py`
- `tui_gateway/methods_tools.py`
- `tests/fork/test_hindsight_rewind.py`
- `tests/gateway/test_undo_rewind_session.py`
- `tests/tui_gateway/test_undo_command.py`
- `tests/agent/test_memory_session_switch.py`
- `tests/agent/test_memory_sync_interrupted.py`
- `docs/LOCAL_MODIFICATIONS.md`

Plugin Fork files:

Paths are relative to `hindsight-integrations/hermes/`; Hermes paths before
2026-09-24 are in parentheses.

- `recall_cache.py` (`fork_features/hindsight_recall_cache.py`)
- `__init__.py` (`plugins/memory/hindsight/__init__.py`)
- `tests_hermes/test_fork_recall_cache.py` (`tests/fork_features/test_hindsight_recall_cache.py`)
- `tests_hermes/test_fork_provider_regressions.py` (`tests/fork/test_hindsight_provider_regressions.py`)
- `tests_hermes/test_fork_recall_preprocessor.py` (`tests/fork/test_hindsight_recall_preprocessor.py`)
- `tests_hermes/test_fork_manual_retain_removed.py` (`tests/fork/test_hindsight_manual_retain_removed.py`)
- `tests_hermes/test_hindsight_provider.py` (`tests/plugins/memory/test_hindsight_provider.py`)
- `tests_hermes/conftest.py` — loads the plugin as `plugins.memory.hindsight`
  on top of the Hermes checkout named by `HERMES_AGENT_ROOT`

What changed:

- Hindsight auto-recall has a bounded synchronous fallback when no carried prior
  snapshot exists, so the first user turn in a new session or after compression
  can receive `<memory-context>` immediately.
- Added `recall_sync_on_cache_miss` and `recall_sync_timeout_seconds` provider
  settings. Defaults: enabled, 5 seconds.
- Current-turn recall snapshots are guarded by a generation counter so a late
  result from an older turn/session cannot overwrite newer recall context.
- The Fork-owned cache lifecycle now lives in
  `fork_features/hindsight_recall_cache.py`: atomic consume, generation-checked
  carry, matching-turn timeout invalidation, Session rotation, Undo invalidation,
  and the synchronous-miss gate. The Hindsight Provider owns API calls, query
  truncation, result formatting, sync-fallback trigger/callback and snapshot
  carry; P5 model decisions and result orchestration live in
  `plugins/memory/hindsight/recall_preprocessor.py`. `MemoryManager` remains
  provider-neutral and only supplies the outer timeout/thread boundary.
- Shared recall/reflect parameter handling lives in a single helper used by the
  synchronous current-turn fallback and P5-generated recall. Hindsight's
  post-turn `queue_prefetch()` hook is intentionally a no-op.

Why it matters:

- The user expects `auto_recall=true` to include relevant Hindsight memory on the
  first turn of fresh sessions and compression-created continuation sessions.
- Compression/session switches must still clear stale recall, while allowing the
  next current query to recall safely.

Merge protection:

- Preserve generation checks when refactoring Hindsight prefetch; clearing
  `_prefetch_result` alone does not stop a timed-out or overlapping older
  current-turn recall from carrying stale context after a newer turn or session
  lifecycle event.
- Preserve a short timeout for synchronous fallback; do not reuse the general
  Hindsight API timeout for first-turn recall.
- Preserve tests covering cache-miss sync recall, tools/auto_recall guards,
  reflect mode, empty P5 recall snapshots, and public-path late-turn generation
  discard.
- Upstream's post-turn queued-prefetch retain-drain feature is not applicable
  while this provider intentionally keeps `queue_prefetch()` as a no-op. Do not
  expose its settings or retain-operation polling as if that path were active.
- Fixed upstream `66666f6e2eca0ae883195a34c66131985ea7dd06` has a different
  `recall_sync` option: it synchronously recalls every eligible turn and defaults
  off. It is not equivalent to this Fork's default-on, cache-miss-only fallback.
  Do not replace one with the other without a separate behavior decision.

Feature docs: `docs/chantxu64/hindsight-sync-cache-miss-recall/README.md`

Verification after the 2026-08-30 boundary migration:

Canonical focused gate, rerun on 2026-08-31:

```bash
scripts/run_tests.sh tests/fork_features/test_hindsight_recall_cache.py tests/fork/test_hindsight_provider_regressions.py tests/plugins/memory/test_hindsight_provider.py tests/agent/test_memory_session_switch.py tests/agent/test_memory_sync_interrupted.py -q
```

- Current canonical result: `84 passed`, `0 failed` across `5` files.

Verification after the 2026-09-24 move to the plugin Fork (fixed upstream
`58c896ea4ebaff5425a068f461b6c6fedadb8b40`): the plugin Fork's own `tests/`
passed `25`; `tests_hermes/` against the merged Hermes candidate passed `174`
with `0` failures; Ruff on the three plugin source files passed. Paths in the
"What changed" and "Merge protection" text below that name
`fork_features/hindsight_recall_cache.py` or `plugins/memory/hindsight/` now
refer to `recall_cache.py` / `__init__.py` / `recall_preprocessor.py` in the
plugin Fork; the only code change during the move was the cache import
becoming the plugin-local `.recall_cache`.

- Seven Fork state contracts were observed RED before each capability existed,
  then GREEN for Session-scoped consume, stale-generation carry rejection,
  matching-turn timeout invalidation, Session rotation, non-invalidating Session
  rebind, Undo invalidation and all synchronous-miss skip conditions. A separate
  structure contract rejects reintroduced legacy fields or compatibility
  properties on the Provider.
- Hindsight/Fork/provider/MemoryManager/Session/Request-only/compression/Gateway
  memory regression set: `384 passed` with `7` third-party deprecation warnings.
- One historical fixed-SHA helper simulation reported `2 → 2` text conflict
  regions. A later fresh review using raw `merge-file` conflict-marker counting
  reported `0 → 0` for the same Provider snapshots and could not reproduce that
  exact count. These method-specific figures are not a stable maintenance
  metric; no conflict-count reduction is claimed. The high-frequency Provider
  file changed by `+56/-99`, moving the concrete state policy behind one Fork
  object.
- Independent `xai-oauth/grok-4.6` `xhigh` review returned `PASS` with `0`
  blocking findings. Its applicable findings were closed before commit:
  `sync_turn` now rebinds the cache Session without clearing carried Recall,
  the structure contract also rejects properties, fixture-only `seed()` is
  labeled, and the verification/file indexes were corrected.

Upstream status: intentional Fork divergence from upstream's every-turn
`recall_sync` option.

### 9. Hindsight P5 recall preprocessor

Status: preserve existing recall policy; adapt to fixed upstream memory interfaces (owner decision 2026-10-29).

Current usage and merge boundary:
- Recall completes before the current model response. Its internal worker is an outer-timeout boundary, not speculative recall for the next turn.
- The installed provider's post-turn `queue_prefetch` is a no-op and `auto_retain` is disabled; the official background sync/prefetch protection is not a reason to enable either path.
- Preserve previous-assistant/turn inputs, provider-declared full wait budgets, timeout invalidation and the memory auxiliary-task registration bridge. The official process-wide prefetch gate uses that same effective provider budget so an allowed slow call is not mislabeled as overdue.
- Retain official generic lifecycle/stability fixes without changing the P5 prompt, configured models, recall-selection rules or current activation settings. Full plugin/host verification remains pending other functional merge decisions.

Date: 2026-07-17; external-prefetch timeout compatibility fix 2026-07-19;
configured model fallback 2026-08-09; orchestration boundary migrated 2026-08-30;
provider side moved to the external plugin Fork 2026-09-24 (see entry 1)

Files:

- `agent/memory_provider.py`
- `agent/memory_manager.py`
- `agent/turn_context.py`
- `agent/codex_runtime.py`
- `agent/auxiliary_client.py`
- `hermes_cli/plugins.py`
- `plugins/memory/__init__.py`
- `tests/agent/test_memory_provider.py`
- `tests/hermes_cli/test_plugin_auxiliary_tasks.py` — since 2026-09-24 exercises
  the auxiliary-task bridge with a user-installed memory plugin source
- `tests/agent/test_run_agent_codex_responses.py`
- `tests/agent/test_auxiliary_client.py`
- `docs/chantxu64/hindsight-p5-recall-preprocessor/README.md`
- `docs/LOCAL_MODIFICATIONS.md`

Plugin Fork files:

Paths are relative to `hindsight-integrations/hermes/`; Hermes paths before
2026-09-24 are in parentheses.

- `recall_preprocessor.py` (`plugins/memory/hindsight/recall_preprocessor.py`)
- `__init__.py` (`plugins/memory/hindsight/__init__.py`)
- `tests_hermes/test_fork_p5_policy.py` (`tests/fork_features/test_hindsight_p5_policy.py`)
- `tests_hermes/test_fork_recall_preprocessor.py` (`tests/fork/test_hindsight_recall_preprocessor.py`)
- `tests_hermes/test_fork_provider_regressions.py` (`tests/fork/test_hindsight_provider_regressions.py`)

What changed:

- Hindsight carries the actual query and ordered result texts used by the
  current turn as a structured snapshot alongside the formatted cache string.
  Its generic post-turn `queue_prefetch()` hook is a no-op, so the completed
  turn's raw user text never starts another recall.
- The current user message, latest completed non-tool assistant response, and
  previous real recall are evaluated by the frozen P5 prompt through the
  standard `auxiliary.hindsight_recall_preprocessor` task. Its configurable
  provider/model/timeout defaults remain `openai-codex / gpt-5.6-luna / 30s`.
  A primary request, response-model validation, or strict-output parse failure
  tries only this task's configured `fallback_chain`; every usable entry must
  name an explicit provider and model, with dynamic, main-chat, and bare custom
  routes rejected before generic resolution. Generic provider discovery and the
  main chat model remain disabled. A fallback on another provider does not
  inherit the primary route's provider-specific `extra_body`; its own positive
  finite timeout is used when present, an omitted timeout inherits the primary
  timeout, and an invalid timeout rejects the fallback chain before resolution.
  This task alone opts into OpenAI Priority Processing through
  `extra_body.service_tier: priority`; the Codex auxiliary adapter projects that
  explicit task-local value to the Responses API's top-level `service_tier`
  field. Plugin-default `extra_body` remains bound to its default provider:
  selecting a different primary provider without an explicit `extra_body` drops
  the inherited request-body defaults, while an explicit user `extra_body` still
  wins.
- Dynamic `main`/`auto` routes are rejected. Bare `custom` is rejected unless
  this task has its own `base_url`, preventing fallback through global custom or
  unrelated API-key providers. Non-Codex provider-reported `response.model`
  values must match the configured model. Reserved canonical equivalents under
  `custom:*` (empty, `auto`, `main`, or `custom` suffixes) follow the same route
  rejection rules.
- The active memory-plugin loader now exposes auxiliary tasks declared by a
  memory provider to Hermes' standard model picker and dashboard registry; the
  bridge is generic and does not special-case Hindsight in the CLI.
- Strict output parsing accepts only `drop_old_refs` plus a one-line string or
  null `new_query`. A non-null query preserves un-dropped old results, appends
  one new read-only recall, and carries that actual merged snapshot to the next
  P5 decision. A null query skips only the new recall: un-dropped old results
  remain injected and carried. Dropping every old ref with a null query clears
  the chain.
- The Fork-only `recall_preprocessor.py` now owns both the model decision and
  the pure result orchestration: old-ref filtering, optional recall callback,
  complete-old-cache restoration, current-query fallback signaling and actual
  snapshot construction. The high-frequency Hindsight Provider supplies the
  bounded recall callback and carries the returned snapshot; it no longer
  imports the raw preprocessor runner or duplicates the P5 branches. Existing
  `MemoryManager`, TurnContext, auxiliary-task registration and Codex model
  provenance remain generic extension seams and were not modified by this
  boundary migration.
- Query generation keeps or omits details according to whether they could have
  existed before the current session and whether they improve retrieval of
  useful history, not according to a field-type whitelist. A fresh commit hash
  or the complete path/name of a just-generated file is omitted and generalized
  to the related historical target; an explicitly historical identifier is not
  removed merely because it has the same field type.
- `MemoryManager` forwards the previous assistant message only to providers
  whose `prefetch` signature opts in, preserving legacy provider compatibility.
- Turn setup also checks the duck-typed manager's `prefetch_all` signature before
  passing the new keyword, preserving older manager substitutes and their memory
  context instead of silently dropping it on `TypeError`.
- The Codex stream consumer captures the terminal response's provider-reported
  model separately from the requested-model compatibility field; P5 validates
  the former before parsing output.
- Preprocessor or generated-recall failures conservatively restore the full old
  cache. Generation, session-switch, and rewind guards clear and protect both
  cached representations; a delayed old-turn synchronous result cannot
  repopulate a new or rewound session.
- External memory providers may declare a complete synchronous prefetch budget.
  Providers without a declaration retain upstream's generic 8-second fail-open
  guard. Hindsight declares the sum of its bounded stages: the configured P5
  primary timeout, the largest valid timeout of any configured fallback model,
  up to two sequential `recall_sync_timeout_seconds` windows, and a 1-second
  outer-guard scheduling margin. A fallback entry without its own timeout uses
  the primary P5 timeout. The second recall covers the branch where a
  P5-generated query fails with no old results and the provider retries the
  current query. With the current 30-second primary, 30-second fallback, and
  10-second recall settings the outer guard is 81 seconds, so it no longer
  truncates the fallback model or either recall stage.
- If the outer guard still times out, `MemoryManager` invokes the provider's
  non-blocking timeout hook. Hindsight invalidates only the abandoned
  turn/generation, so its late result cannot become a future carried snapshot.
  A stale-session prefetch is rejected before consuming current-session state.

Why it matters:

- Short continuations such as “继续” and “修吧” can inherit a specific target
  from the previous assistant analysis without sending those phrases or the
  full assistant response directly to Hindsight.
- The user accepts conservative side-topic retention, but does not accept a
  hard coverage gate that suppresses memory needed for the next answer or a
  post-turn duplicate recall using the raw user message.

Merge protection:

- Preserve P5 prompt SHA-256
  `b9b182478b41ab593398bb1649b8a318ab7f59464cd4abe5681a7add6481106f`
  unless the user explicitly approves and evaluates a successor.
- Preserve the explicit configurable auxiliary task, its evaluated Luna/30-second
  defaults, its task-local configured fallback chain, Codex provider-reported
  terminal-model validation, non-Codex `response.model` validation, and strict
  schema validation. Do not replace the task-local chain with generic provider
  discovery or a main-chat-model fallback. Continue rejecting `auto`, `main`,
  bare `custom`, and their reserved `custom:*` canonical equivalents. Do not
  treat the Codex adapter's requested-model `.model` compatibility field as
  independent backend-model evidence.
- Keep query/result snapshots under the same generation, session-switch, and
  rewind lifecycle as `_prefetch_result`; do not preserve one cache
  representation without the other. Preserve the no-op post-turn hook and carry
  only the query/results actually used by the current turn.
- Preserve fail-open restoration of old recall and the tools/auto_recall/
  shutdown guards.
- Keep old-ref selection, new-query recall and failure restoration in the
  Fork-only P5 module. Do not re-export `run_recall_preprocessor` from the
  Provider or copy those branches back into `plugins/memory/hindsight/__init__.py`.
- The P5 orchestration commit `541b8f1083` statically depends on the Recall cache
  lifecycle from `b7cf9981c7`. Revert P5 first and the cache lifecycle second;
  retaining P5 after removing the cache unit is unsupported.
- Preserve provider-specific prefetch budgeting. Do not replace the generic
  external-provider 8-second guard with a Hindsight-specific global constant,
  and do not let that generic guard silently override P5/recall stage timeouts.
- Do not reintroduce rejected P6 behavior that forces `new_query=null` merely
  because old results appear to cover the target.
- Run the focused command documented in the feature README after conflicts
  touching memory prefetch, turn context, Hindsight, or auxiliary routing.

Verification after the 2026-08-30 orchestration migration:

- Six policy/boundary contracts were observed RED then GREEN: missing
  orchestration entry, P5-route failure restoration, generated-query Recall
  failure restoration, all-old-refs chain clearing, and removal of the Provider
  raw-runner alias, plus rejection of a non-fallback outcome without a snapshot.
  Four adjacent contracts for no-old-result fallback, null reuse and successful
  empty Recall were GREEN through those shared branches.
- Historical direct-pytest P5 focused integration gate: `302 passed`.
- Historical direct-pytest Hindsight/MemoryManager/Request-only/compression/
  Session/Gateway expanded gate: `394 passed` with `7` third-party deprecation
  warnings.
- Prompt SHA-256 remained
  `b9b182478b41ab593398bb1649b8a318ab7f59464cd4abe5681a7add6481106f`.
- The historical helper simulation reported `2 → 2` text conflict regions and
  attributed both to unrelated retain/observation areas. A later raw
  `merge-file` marker count reported `0 → 0` and could not reproduce that exact
  count. The figures are method-specific and are not used as a stable metric;
  no conflict-count reduction is claimed. The high-frequency Provider changed
  by `+17/-61`, the Fork-only P5 module by `+76/-1`, and no `agent/`,
  `hermes_cli/`, or generic memory-plugin bridge file changed in this unit.
- Independent `xai-oauth/grok-4.6` `xhigh` review returned `PASS` with `0`
  blocking findings. Its two applicable findings were closed before commit:
  Runtime Flow now assigns filtering/recall/outcome work to the P5 module, and
  the Provider explicitly rejects a non-fallback outcome without a snapshot
  instead of silently reusing old text.
- A later full fourth-batch review using `openai-codex/gpt-5.6-sol` with `max`
  reasoning returned `PATCH` for documentation only and `0` blocking findings;
  all three code commits were recommended for retention. The responsibility map,
  static dependency/revert order and canonical test commands were corrected.
- Canonical `scripts/run_tests.sh` follow-up on 2026-08-31 passed all three
  focused gates: request-only/cache routing `345`, cache-miss lifecycle `84`,
  and P5 integration `480`, with `0` failures.
- A fresh final-state `xai-oauth/grok-4.6` `xhigh` review independently returned
  `PASS` with `0` blocking findings and recommended retaining all four commits.
  It did not rerun the canonical tests or perform Gateway/external-API runtime
  validation.

Feature docs: `docs/chantxu64/hindsight-p5-recall-preprocessor/README.md`

Upstream status: fork-only.

## Historical / reverted modifications

### 3. MLX Whisper local STT provider

Status: historical / reverted per user decision

Date: 2026-04-20 to 2026-07-09

Historical commit: `ae8c0acd`

Historical files:

- `tools/transcription_tools.py`
- `agent/transcription_registry.py`
- `tests/fork/test_mlx_whisper_stt.py`

Historical behavior:

- Added `mlx_whisper` as a first-class local STT provider on macOS / Apple Silicon.
- Added model aliases such as `tiny`, `base`, `small`, `medium`, `large-v3`, and `turbo`.
- Auto-detection could choose MLX Whisper on Darwin when `faster-whisper` was not available.

Current status:

- On 2026-07-09 the user explicitly decided: "不要保留MLX Whisper了，反正现在我也不用了，这两个都以上游为准吧"。
- The fork now follows upstream STT providers for this area.
- MLX Whisper code, tests, registry entries, auto-detect branches, and provider docs are historical only.

Merge protection:

- Do not revive `_HAS_MLX_WHISPER`, `MLX_MODEL_ALIASES`, `_normalize_mlx_model`, `_transcribe_mlx_whisper`, or `stt.provider: mlx_whisper` unless the user explicitly requests it again.
- Future STT merges should preserve upstream behavior plus the active fork `custom_api` provider, not the old MLX Whisper provider.

Upstream status: reverted per user decision.

### 2. MoA custom provider support

Status: abandoned / superseded by upstream MoA architecture

Date: 2026-04-20 to 2026-06-29

Historical commits:

- `5c5ffe04` — provider-agnostic MoA adaptation
- `e60e548b` — tests for the provider-agnostic architecture
- `a0fc0fa0` — custom endpoint 401 authentication fix

Historical files:

- `tools/mixture_of_agents_tool.py` — removed during the 2026-06-29 upstream sync
- `tests/tools/test_mixture_of_agents_tool.py` — removed during the 2026-06-29 upstream sync
- `hermes_cli/config.py`
- `hermes_cli/runtime_provider.py`

Current status:

- Upstream replaced the old MoA model tool with the official MoA virtual-provider
  architecture: presets, model picker integration, `agent/moa_loop.py`,
  `hermes_cli/moa_config.py`, `hermes_cli/moa_cmd.py`, and related tests/docs.
- On 2026-06-29 the user explicitly decided: "MoA 的以官方为准吧，放弃我们自己的Fork修改".
- The old fork `mixture_of_agents_tool` and its tests must not be resurrected as
  active fork behavior.

Merge protection:

- Future upstream syncs should keep the official MoA architecture as canonical.
- If custom-provider MoA behavior breaks again, fix it in the official MoA
  virtual-provider / runtime-provider path, not by reviving
  `tools/mixture_of_agents_tool.py`.
- Treat mentions of the old MoA tool as historical evidence only.

Upstream status: superseded by upstream official MoA.

### 8. Review prompt / `skill_manage` config overrides

Date: 2026-04-22 to 2026-05-09

Commits:

- `907e6bd6` — initial `skills.skill_review_prompt` configurability
- `afc0f3d1` — documented entry 10
- `13446fdd` — memory/combined prompts and `skill_manage_description`
- `78607d74` — fallback fix for bare-object tests

Files:

- `run_agent.py`
- `tools/skill_manager_tool.py`
- `tests/agent/test_background_review.py`
- `docs/LOCAL_MODIFICATIONS.md`

What changed historically:

- Background review prompts could be overridden from `config.yaml`:
  - `skills.skill_review_prompt`
  - `skills.memory_review_prompt`
  - `skills.combined_review_prompt`
- The `skill_manage` tool description could be overridden from:
  - `skills.skill_manage_description`

Current status:

- Reverted / disabled in code.
- Background review now uses the built-in class prompt constants directly.
- `skill_manage` now uses its built-in schema description directly.
- Config keys above may exist in user config but should be ignored by code.

Why this matters:

- The config-driven prompt override was not useful in practice and made behavior
  harder to reason about.
- Future merges must not preserve or revive this feature just because older
  commits and docs mention it.

Merge protection:

- Do not reintroduce `_skill_review_prompt`, `_memory_review_prompt`, or
  `_combined_review_prompt` instance attributes loaded from config.
- Do not reintroduce `_load_skill_manage_description()` or config-backed
  `skills.skill_manage_description` loading.
- Preserve the regression test that proves configured instance prompts are not
  used by background review.

Upstream status: reverted fork-only experiment.

### 16. Prompt execution-contract deduplication

Status: historical / reverted per user decision

Date introduced: 2026-07-17

Date reverted: 2026-08-30

Historical files:

- `agent/prompt_builder.py`
- `agent/system_prompt.py`
- `tests/agent/test_prompt_builder.py`
- `docs/LOCAL_MODIFICATIONS.md`

Historical behavior:

- Replaced upstream's repeated persistence language with a bounded universal
  execution contract and a narrower same-response tool-follow-through block.
- Removed the extra Gemini/Gemma `Keep going` directive.

Current status:

- The user explicitly chose to restore current `upstream/main` after being told
  that it still contains the stronger `Keep working until the task is actually
  complete` and Gemini/Gemma `Keep going` directives.
- Prompt constants, their assembly comment, and tests now follow the current
  upstream behavior for this area.

Merge protection:

- Do not restore the former bounded execution contract during an upstream merge
  unless the user explicitly requests that behavior again.
- Keep current upstream Prompt behavior canonical for this area.

Upstream status: restored to current upstream per user decision.

## Active modifications (continued)

### 9. Hindsight manual full-session retain

Status: obsolete (retired 2026-08-25)

Date introduced: 2026-05-21

Retirement decision:

- Removed the fork-owned Hermes `/retain` command, `retain_on_new` / `retain_on_new_timeout_seconds`, retain-before-`/new` / `/reset` gates, TUI boundary RPC/state, provider-owned `retain_turns.sqlite3` readers/writers, submission ledger/replay/lineage machinery, and Hindsight-specific persistent rewind bookkeeping.
- Do not resurrect this chain during upstream merges. The historical local `$HERMES_HOME/hindsight/retain_turns.sqlite3` file is intentionally left untouched as inert audit data; runtime code must not create, read, migrate, or write it.
- Preserve the official model-visible `hindsight_retain`, `hindsight_recall`, and `hindsight_reflect` tools. `hindsight_retain` continues to use the configured Bank plus normal tags, context, source, and metadata behavior.
- Preserve the official automatic Retain implementation for upstream compatibility, but this installation keeps `auto_retain=false`; `/new`, `/reset`, and `/undo` no longer cause fork-owned Hindsight persistence.
- Preserve Unicode-safe official turn serialization (`json.dumps(..., ensure_ascii=False)`), normal Bank selection, Recall/P5/cache behavior, generic `MemoryProvider` / `MemoryManager` rewind lifecycle, SessionDB active-only rewind, and normal session switching.
- Preserve shared `messages=` support in the generic memory pipeline because providers other than Hindsight use it; Hindsight no longer consumes it for a private ledger.
- The active Langfuse candidate generator and delayed writer are Fork-owned under `fork_features/hindsight_retain/`. The separate config-defined Quick Command consumer below owns their Hindsight write/monitor contract and does not revive this retired provider-owned chain, the legacy SQLite ledger, `/new` integration, replay, or provider lifecycle hooks.
- Current sync retirement decision: remove the leftover `get_messages_as_conversation` `include_timestamps` and `order_by` switches from the isolated candidate. Their former CLI/Gateway manual-Retain callers were removed in `b3041e0926`; current Retain/monitor readers use their own SQL. Adopt the fixed official reader unchanged: it retains original message timestamps and uses insertion order, including normal tool-call adjacency. Do not change the separate Retain/monitor SQL or revive the old chain. `tests/fork/test_hermes_state_transcript.py` retains the default timestamp/order regressions and verifies that the retired switches are rejected; merge-wide validation and deployment remain separate.

Retirement verification:

- Anti-resurrection regression: `tests/fork/test_hindsight_manual_retain_removed.py`
  (since 2026-09-24: `tests_hermes/test_fork_manual_retain_removed.py` in the plugin Fork, see entry 1).
- Recall/P5 fork regressions remain in `tests/fork/test_hindsight_provider_regressions.py`
  (since 2026-09-24: `tests_hermes/test_fork_provider_regressions.py` in the plugin Fork); official provider tests continue to own automatic Retain and tool behavior.
- Verification completed on 2026-08-25: Hindsight provider, anti-resurrection,
  Recall/P5, and rewind suites passed `74`; adjacent CLI/Gateway/TUI-Gateway
  session-switch/reset/undo suites passed `86`; Fork + command-registry + Slack
  suites passed `698`; focused TUI suites passed `83` plus TypeScript typecheck
  and ESLint. `py_compile` and `git diff --check` passed. Production residual
  scan found zero legacy command/ledger symbols; only negative guard assertions
  and this retirement record retain their names.
- Independent diff review initially blocked on two stale production comments and
  an active-delta checklist that still named retired files. Those references were
  corrected; the exact stale-reference and provider-ledger scans then returned
  zero, and the post-review command/Slack/anti-resurrection set passed `225`.

Upstream status: fork-only feature retired; official Hindsight tools and automatic Retain implementation retained.

### 9a. Session-bound Retain through the official command plugin

- ID: `gateway-session-aware-quick-command` (stable historical ID)
- Status: active; legacy exec identity bridge retired in the current candidate
- Depends on: official command-plugin session context and the existing Retain scheduler
- Source boundary: independent opt-in directory plugin; no custom Gateway exec dispatch

Files / touchpoints:

- `fork_features/hindsight_retain/__init__.py` — package marker for the delayed-Retain feature.
- `plugins/hindsight-retain-command/plugin.yaml`, `plugins/hindsight-retain-command/__init__.py` — opt-in official command registration, scoped settings, existing slash policy, readable receipts and unchanged scheduler invocation.
- `tests/fork/test_retain_command_plugin.py` — real plugin loader/discovery/settings and scheduler boundary tests; worker creation is intercepted.
- `tests/fork/test_gateway_quick_command_session_env.py` — migrated official-parameter and messaging-source coverage; the obsolete exec boolean opt-in itself is retired.
- `tests/fork/test_quick_command_multiplex_routing.py` — normal GatewayRunner/SessionStore tests for real cross-profile routes, missing mappings, group/thread policy, async lookup and concurrent chats/topics.
- Historical touchpoint: `gateway/run_inbound.py`; the old overriding exec/plugin methods are removed, leaving the official inherited command entry unchanged. Other independent merge conflicts in that file are not covered by this decision.
- `fork_features/hindsight_retain/retain_integrity.py` — Fork-owned delayed Retain scheduler, writer, receipt scanner, and remote verifier
- `fork_features/hindsight_retain/langfuse_hindsight_export.py` — Fork-owned Langfuse candidate exporter with request-time cutoff filtering
- `tests/fork/test_hindsight_retain_integrity.py` and `tests/fork/test_langfuse_hindsight_export.py` — Fork-owned Retain/exporter regression coverage
- Machine-local consumers outside this repository: `~/.hermes/config.yaml`, `~/.hermes/hindsight/config.json`, `~/.hermes/scripts/check-hermes-hindsight.py`, and `~/.hermes/scripts/hindsight_monitor_html.py`

Intent / invariants:

- The official command-plugin API supplies the exact current durable `session_id`. The handler never chooses a recent session, creates one, reads a process-global session ID, or accepts a replacement ID in typed arguments. Missing session identity is refused with a user-visible receipt.
- Each enabled profile owns its registration and settings. A handler invoked under another profile home refuses before scheduling. Explicit absolute `python_executable`, `output_root`, `journal_path`, `state_db_path` and `hindsight_config_path` settings preserve the existing launch choices without cross-profile fallbacks. Bank/content/remote-target behavior remains in the existing scheduler/writer.
- The command remains messaging-only; local CLI/TUI/Desktop invocation is refused rather than extending the old Gateway-only feature. The existing official slash admin/user policy is rechecked in the calling profile. Scheduling/config errors return failure receipts and do not fall through into an agent turn or expose raw exception contents.
- The old exec `session_env` switch and its private lookup/environment injection are retired. Ordinary exec commands inherit the official implementation, including cwd handling and timeout/cancellation process cleanup; no watcher or new scheduler is added.
- Deployment must remove the same-name config-defined `quick_commands.retain` when enabling `hindsight-retain-command`, because quick commands take precedence over plugin commands. The current sync only prepares a default-profile switch preview; it does not change live config or other profiles. All other profiles still using the old opt-in must be separately migrated before deploying this core retirement.
- `/retain` calls the existing Fork-owned `schedule_retain` function with the exact official session ID, explicit launch paths, `delay_seconds=1200` and `remote_expectation=expected`. It validates the configured Bank, writes the same lock-protected, append-only, fsynced `scheduled` receipt containing the exact triggering session, request-time cutoff and `due_at=requested_at+1200s`, starts the same detached child with closed stdio, and returns immediately. The plugin returns the existing concise Chinese success/failure receipt; the standalone CLI still defaults to JSON and retains its `--output-format text` option. The user-selected worker remains intentionally non-durable: Gateway or machine shutdown can lose it; no Cron, replay or restart recovery is added. The existing scanner alerts when a scheduled attempt is past due plus grace without a started receipt.
- The detached child waits only until its fixed `due_at`, then records `started` and reads Langfuse. Candidate filtering is per message timestamp and includes only content at or before the request-time cutoff; waiting 20 minutes is solely for Langfuse synchronization and must not include later messages from the same session. Because sanitized Langfuse v4 exports can contain only `Hermes turn` chains, candidate construction also reads the exact session's StateDB in query-only mode: it supplements de-duplicated user rows carrying a direct `platform_message_id`, visible assistant replies from active or compacted history, and successful `clarify` question/choice/response events. Assistant tool calls, hidden/internal notifications, runtime wrappers, standalone compression summaries, empty rows, and physical active/compacted copies are excluded; externally submitted text is forcibly secret-redacted. Missing events are inserted by source order/timestamp without replacing Langfuse final-answer evidence. Artifacts live under `<session_id>/<attempt_id>` with directory mode `0700` and file mode `0600`, so repeated calls cannot overwrite evidence for an earlier attempt. Before `export_succeeded`, one validator proves session/Document identity, canonical UUID, `turns == json.loads(document_content)`, recomputed counts and SHA-256, fsyncs every manifest artifact and the directory, and binds that immutable hash into later receipts. Before any expected remote POST, the writer requires this StateDB reconciliation to consume each matching candidate occurrence at most once and to report every source event matched or added with zero uncovered events. An independent cutoff snapshot then enforces separate user/assistant lower bounds, including projected `clarify` replies/questions, so a single missing visible event blocks before submit; the conservative severe-total-gap rule remains as an additional guard. Each blocked case records its own receipt and returns without loading remote config or sending data; export-only runs still preserve the local candidate for investigation.
- The verified writer targets the literal URL `https://hindsight-api.chantx.top`; it reads `bank_id` and optional `retain_context` from the active profile's `hindsight/config.json` when the caller left the default path and `HERMES_HOME` points at a directory containing that file. An explicit `--hindsight-config` still wins. Otherwise it reads `~/.hermes/hindsight/config.json`. This lookup happens before any remote-write receipt or POST. Missing, empty, wrong-type, or URL-unsafe Bank values fail closed with no environment-variable or hard-coded fallback. A missing `retain_context` uses the retired provider's default `conversation between Hermes Agent and the User`; null/empty omits it. The Hindsight item otherwise matches the retired manual `/retain` contract: `content`, optional configured `context`, `document_id=session_id`, and `update_mode=replace`; it sends no Retain `tags`, `metadata`, `timestamp`, or `occurred_at`. Attempt/schema/hash/count facts stay only in the local candidate, manifest, and journal. Submission remains asynchronous with `operation_id=attempt_id`.
- The remote receipt sequence is `remote_write_started` before POST, then `remote_write_accepted` only after a matching Bank/item/async/operation response. Definite 4xx rejection and transport/response uncertainty are distinct receipts. An uncertain POST is never retried; the monitor queries the original deterministic operation. The Quick Command returns `scheduled`; later receipts separately prove extraction, acceptance, operation completion, and exact Document content.
- The daily Hindsight attempt monitor takes a shared journal lock, preserves earlier valid attempts after a torn final JSONL line while emitting a dedicated high alert, and distinguishes lost scheduled workers, local interruption, unverified-reconciliation blocks, single-role visible-event gaps, severe total gaps, invalid confirmed-only repair scopes, write-not-started/rejected/uncertain, operation missing/pending/stalled/failed/unavailable/identity or metadata mismatch, extraction errors, Document identity/missing/unavailable, severe content loss, and exact-hash mismatch. Either blocked-candidate receipt produces one explicit alert without a second false “write not started” alert. A historical confirmed-only repair may bypass the live full-session size comparison only when its candidate audit proves one unchanged base hash, unique selected occurrence IDs, `old+inserted=candidate` message counts, and preservation of all old messages as an ordered subsequence; malformed or partial repair receipts fail closed. When an older unguarded attempt completed and the remote Document exactly matches its severe incomplete candidate, that same candidate alert carries the completed remote status so reports state that the remote Document was overwritten rather than calling the remote impact unknown. Remote success requires a completed `retain`/`batch_retain` operation with an explicit integer `extraction_errors_count=0`, matching operation and Document identities, and exact `Document.original_text` hash. A later `remote_write_started` generation supersedes older current-Document comparisons without claiming that the newer operation succeeded.
- A historical local `export_failed` is retained as an informational `retain_export_recovered` notice when this scan verifies a later full-save attempt for the same session/Document, with a cutoff covering the failed request, a completed operation without extraction errors, and an exact match against the current remote Document. A historical `retain_candidate_visible_event_gap` becomes informational `retain_visible_event_gap_recovered` only when a later full save started after that block, its cutoff covers the blocked request, the lines reconstructed at that cutoff match the original block receipt counts, and the current remote Document contains each missing line at least as many times as the blocked candidate already had plus the missing occurrences. A later save that matches its own candidate but omits those lines, reuses an already-present copy of the same text, started before the block, or no longer matches the original receipt counts, does not clear the block. A missed scheduled worker, or an earlier successful run covering a subsequently failed duplicate, produces `retain_save_covered`; earlier/same-time coverage requires explicit request cutoffs on both attempts, not guessed start-time equivalence. Original attempt failures and delivery keys remain visible. Local-only exports, partial repair scopes, stale cutoffs, invalid candidate receipts, and unverified remote state cannot resolve an alert. A legacy receipt without a manifest field is verified through its candidate identity, recomputed counts and hash; a manifest promised by a receipt must still exist and match. Normal and fallback reports distinguish history from current save impact and never equate candidate-byte success with full source completeness. Other candidate/content alerts remain independent; the 30-day delivery-key policy is unchanged.
- The machine-local monitor preserves raw StateDB lifecycle flags separately from its high-recall comparison projection. Inactive/non-compacted clarification evidence remains reviewable with an explicit ambiguity warning; projection must not masquerade as an active source row or silently suppress the candidate. Only within one independently identified multi-question `clarify` result, both paired and questions-then-answers rendering are equivalent; question/answer order, counts and cross-form order remain checked.
- New writer Documents are owned by this attempt/operation/hash audit and are excluded from the retired provider-ledger/unmapped Document audit. Legacy StateDB and SQLite ledgers are opened with URI `mode=ro` plus `PRAGMA query_only=ON`; writer, remote Document audit, and legacy shared-bank audit all use the Bank loaded from the default profile's Hindsight config. StateDB is cross-evidence only and cannot substitute for the fsynced attempt intent.
- Retain StateDB cross-evidence treats the configured `--state-db` as the entry point to one Hermes home: it matches the exact session ID against the default StateDB and every `profiles/*/state.db`, then passes that exact resolved database to both the request-cutoff snapshot and candidate exporter. A previously recorded `session_found=false` snapshot is rebuilt at its original cutoff when the exact session is now found, so fixing profile discovery restores the content check instead of merely suppressing the missing-session alert. It never chooses a recent session, combines profiles, changes the remote write target, or suppresses a session that is absent from every StateDB.
- Candidate construction drops two classes of duplicate only when the local evidence proves they are physical/retry copies. (a) A failed upstream model-call chain is collapsed only when the immediately following turn(s) carry the same cleaned user input, each begins within five minutes of the previous failure ending, and the contiguous chain ends in a successful answer. A distant or intervened same-text message is a new real event and is preserved; a failed turn with no proven retry also keeps its user message. (b) StateDB assistant rows are collapsed by the strongest available logical identity, in order: the provider output-message ids stored in `codex_message_items` (Responses-API sessions); else the native durable `display_identity`; else exact `(body, timestamp)`. Compaction copies the provider items verbatim into every clone, even when the clone receives a new timestamp and a new `display_identity`; a later real reply receives new ids even when its visible text is identical. Rows from providers without those ids fall through to `display_identity`, so compaction clones that received a new identity can still duplicate there; fixing that belongs to the compaction write path, not Retain. Legacy databases without either identity fail open: marker position or body equality alone never deletes a row. This intentionally prefers a possible duplicate over losing a real repeated message.
- A merged compaction carrier (`[PRIOR CONTEXT …]` header + carried reply + `[END OF PRIOR CONTEXT — COMPACTION SUMMARY BELOW]` + summary, written by `ContextCompressor._merge_summary_into_tail_row`) contributes only its carried reply to the candidate; the summary body never enters Retain. The carrier is recognized only when the summary prefix follows the delimiter, matching the compressor's own classification. A carrier with an empty prior part contributes nothing. The exporter keeps literal copies of both markers because it runs without importing the agent package; a regression test pins them to the compressor constants and round-trips a real merged row.
- The pre-submit cutoff snapshot in `retain_integrity.py` shares the exporter's assistant carrier/logical-key rules and user platform/redirect identity evidence (always loading the real exporter, not a caller-supplied test stub). Compaction copies with changed timestamps count once; same-text messages with different platform ids or redirect tool-call anchors remain separate. Unidentified user rows retain the conservative body/timestamp lower bound rather than disappearing merely because reconciliation cannot supplement them. Two additional exclusions require concrete provenance: a joined user copy must exactly concatenate adjacent, still-counted compacted platform originals and retain the first timestamp without a new platform id; a delegated seed must be the session's initial untagged user row, have matching `_delegate_from`/parent metadata, and exactly match an earlier parent `delegate_task` goal. Later real repeats and incomplete evidence remain counted.
- StateDB `clarify` recovery joins retained call identities to their earliest non-compacted call/result rows in the same session and request-time cutoff, including originals parked outside the active context. This restores full questions, offered choices and answers instead of compressed tool copies, while preserving original event ordering. Historical calls absent from the retained history are not revived; distinct calls with identical text remain distinct, and timeout placeholders remain excluded.
- Two Hermes-authored rows never enter Retain as user messages. (a) A clarify answer that is exactly the gateway `[user did not respond within Nm]` placeholder or the CLI `tools/clarify_tool.py::TIMEOUT_RESPONSE` sentinel is dropped on both the Langfuse clarify path and the StateDB clarify projection; the clarify question itself stays. (b) An automatic kanban wake turn (`gateway.kanban.wake.message` header naming a `t_xxxxxxxx` task id and ending with one of the localized `gateway.kanban.wake.guidance` values) is dropped, also when it arrives inside the Gateway origin wrapper. Only whole-row matches are removed; a real user message that merely starts with `[kanban]` or quotes the timeout text is kept. Tests pin the literals to `tools/clarify_tool.py` and `locales/*.yaml`; the daily monitor drops the same clarify sentinel.
- HeartBeat 2.0 (profile plugin `heartbeat2`, outside this repository) never enters Retain as user text. (a) A scheduled wake turn — a row that starts with the plugin's `⟦pulse o:<id> a:<n>⟧` marker — is dropped as a whole; the assistant's reply to that wake is kept (owner decision 2026-11-02). (b) The plugin's `pre_llm_call` notices appended after the user's words (armed-count line, limits-changed line, stall/orphan/missed/unacknowledged/stopped notices, and the governor pause card whose reason may carry a nested-parenthesis cache line) are cut only when an entire trailing paragraph consists of those exact notice lines. Known limits: a pause card whose wake title spans several lines is not recognized; a final user paragraph that is exactly a full notice line with no other text is treated as the notice. User text that mentions `/pulse`, quotes part of a notice, or contains the marker anywhere but the row start is kept. The exporter holds literal copies of the plugin's notice formats; when the plugin changes its wording, update `_HEARTBEAT_NOTICE_LINE_RES` and its regression test together. The machine-local daily monitor (`~/.hermes/scripts/check-hermes-hindsight.py`, `HEARTBEAT_WAKE_RE` / `HEARTBEAT_NOTICE_LINE_RES`) applies the same rule to StateDB, Langfuse and Document user text so the intentional drop is not reported as a missing user message; its test checks the two sides agree.
- A mid-turn correction whose provider-bound copy is `[Context from the interrupted assistant response]` scaffold + Gateway routing header + user words is cleaned by removing the scaffold before splitting the routing header. Otherwise the header survives, the row no longer equals its clean StateDB/Langfuse copy, and the same user message is stored twice (once clean, once with the header). A routing header that appears after user words is a different shape and is not covered.
- StateDB reconciliation restores legacy mid-turn user corrections written by `agent/conversation_loop.py::_apply_active_turn_redirect`: a hidden empty assistant placeholder immediately followed (under 1 ms) by a user row without `platform_message_id` or display kind. These rows never reach Langfuse, so the exporter adds them as `redirect_user` events in every active/compacted state; the placeholder itself is never exported. Compaction copies are collapsed by the row before the placeholder (same `tool_call_id` + same words), falling back to exact `(timestamp, words)`; the same words after a different tool call are a new real message. A user row without a platform id that lacks this exact pair stays unproven and is not added.
- `/Users/robot/.hermes/scripts/check-hermes-hindsight.py` canonicalizes the Gateway routing header off StateDB user rows before comparing them against candidate text. StateDB stores the wrapper; the candidate stores the bare body, so without this the monitor reports phantom "missing user message" alerts. Body text that merely mentions the header without matching the full wrapper must not be truncated.
- Active-turn OUT-OF-BAND frames are unwrapped only with the exact producer opening/closing pair before reading Gateway origin identity. This restores the real platform id nested inside the frame; it does not add identity-less user text by keyword or revive a retired provider ledger. Producer-shape tests pin the frame to the real prompt builder.
- A Langfuse joined user input is split only when its whole normalized body exactly equals a unique adjacent sequence of at least two identified StateDB user events, bounded by their timestamps and the next known event. Existing atomic occurrences in the same interval are consumed once; separately delivered joined messages, intervening assistant replies, ambiguous matches and missing timing evidence stay unchanged. No global text or substring deduplication is allowed.
- A failed/cancelled batch operation can prove completed storage through all declared child operations only after fresh GETs verify unique child ids, both directions of the parent relationship, matching Document ids, completed leaf types, explicit zero extraction errors and exact item totals. The current remote Document must still exactly match the submitted candidate hash. The monitor preserves an informational parent-state inconsistency instead of claiming failure or recommending a replay; it never rewrites the remote operation and never equates saved candidate bytes with full source completeness.
- The machine-local monitor reuses the exporter’s query-only StateDB identity/format projection, not generated candidate content. Independent source rows include retained compacted history, original clarify events, assistant logical identities, and exact wrapped user origins. Langfuse answers use turn completion timestamps rather than turn-start timestamps; cross-source merging uses the shared time axis. The raw occurrence-count evidence and unresolved content candidates remain visible. Parent-state status has explicit normal/fallback report wording.
- The writer/exporter are managed Fork components. The machine-local daily monitor and deployment configuration remain profile-local; all stay outside the retired Hindsight provider chain, `/new`, generic `/undo`, and CLI/TUI/Desktop lifecycles.

Merge decision:

- Preserve when: explicit Retain still needs the exact current Hermes session identity and the independently managed delayed writer.
- Drop the old core bridge: owner selected the official command-plugin session-parameter API as its replacement. Do not restore private exec methods or `session_env` injection during later merges.
- Ask user when: changing the current-session contract, launch paths, Bank, stable ID mapping, or replace semantics; adding route fallback/session creation, automatic retry/replay, other surfaces, or coupling to `/new` or memory-provider lifecycles.

Verification:

```bash
scripts/run_tests.sh tests/fork/test_retain_command_plugin.py tests/fork/test_gateway_quick_command_session_env.py tests/fork/test_quick_command_multiplex_routing.py tests/fork/test_hindsight_retain_integrity.py tests/fork/test_langfuse_hindsight_export.py tests/hermes_cli/test_quick_commands.py tests/hermes_cli/test_plugin_command_source.py tests/gateway/test_exec_quick_command_tree.py
python3 -m py_compile gateway/run.py fork_features/hindsight_retain/retain_integrity.py fork_features/hindsight_retain/langfuse_hindsight_export.py tests/fork/test_gateway_quick_command_session_env.py tests/fork/test_hindsight_retain_integrity.py tests/fork/test_langfuse_hindsight_export.py /Users/robot/.hermes/scripts/check-hermes-hindsight.py /Users/robot/.hermes/scripts/hindsight_monitor_html.py
git diff --check
```

- 2026-09-22 data-integrity follow-up: the three Retain/Gateway files reported
  `131 passed`, the canonical Quick Command file reported `8 passed`, and the disk-cleanup
  file reported `36 passed`. The three new behavior regressions each failed against the
  corresponding unsafe behavior before turning green. Ruff, Python compilation, and
  `git diff --check` passed. No Gateway restart, commit, Push, or remote write was performed.

- Upstream status: fork-only
- Last validated: Fork `748b3f9808584174c8fe98a82ec0214cbe724028` plus local Retain fixes; original-cutoff candidate replay, independent source monitor replay, live read-only parent/child/Document checks, and targeted regressions verified. Full-repository tests, actual remote writes and post-restart Gateway behavior were not exercised. Expanded machine-local tests have unrelated evaluator failures and test-environment assumptions; see the JSONL verification record.
- Feature docs: this maintenance entry and [change/verification ledger](chantxu64/hindsight-retain/changes.jsonl); Fork-owned scripts expose `schedule`, internal `execute-scheduled`, legacy immediate `export`, and read-only `scan`
- Current fixed-snapshot sync: owner explicitly selected the independent official command plugin. Candidate plugin loader/settings/scheduler and official-command-entry validation are separate from the complete GatewayRunner tests, which remain blocked until unrelated shared-source conflicts are resolved. No live plugin/config/service activation or real Retain/monitor execution is part of this change.

### Telegram quick-command menu discovery

- ID: `telegram-quick-command-menu`
- Status: active
- Depends on: none — uses upstream config-defined Quick Commands and Telegram menu pipeline
- Source boundary: logical-only

Files / touchpoints:
- `hermes_cli/commands_platforms.py` — menu discovery and candidate composition only
- `tests/fork/test_telegram_quick_command_menu.py` — config-to-menu and real adapter registration seam

Intent / invariants:
- Telegram menus include valid config-defined `exec` and `alias` Quick Commands without executing them. Only literal `[a-z0-9_]{1,32}` names are published: no sanitization/truncation that would break exact execution lookup. Malformed entries are skipped; descriptions preserve the configured text or reuse the existing localized `Run /{name}` fallback, never the shell command or alias target. User-authored descriptions are not automatically translated.
- Built-in names and aliases retain precedence; same-name quick commands do not duplicate or replace their menu entry. Quick Commands precede colliding plugins/skills, matching dispatch. Explicit menu priorities and upstream common-command priorities remain first, then configured Quick Commands before unprioritized built-ins/plugins/skills. Existing menu cap and hidden-count behavior remain shared.
- Default/private/group/forum registration all use the same generator. Discovery uses the current Hermes home's read-only config loader; no global bot registration, command execution, permission, restart, Retain, CLI/TUI/Desktop or other-platform behavior is changed. Menu refresh follows the existing adapter registration lifecycle, not a new hot-reload mechanism.

Merge decision:
- Preserve when: upstream Telegram discovery omits config-defined Quick Commands.
- Drop when: upstream covers the same names, precedence, priority and adapter-level behavior and the user accepts replacement.
- Ask user when: changing dispatch, adding name rewriting or automatic menu refresh, or changing which commands win collisions.

Verification:
```bash
scripts/run_tests.sh tests/fork/test_telegram_quick_command_menu.py tests/hermes_cli/test_commands.py tests/gateway/test_telegram_forum_commands.py tests/hermes_cli/test_quick_commands.py tests/fork/test_gateway_quick_command_session_env.py tests/fork/test_telegram_account_retirement.py
```
- Upstream status: fork-only
- Last validated: upstream `72a3277cd7937fd0f0a2a3e3fddbed21d7b1c8bd` (local reference, no fetch); Fork based on `85dcb613d4` plus this change. After the user restarted Gateway, Telegram `getMyCommands` confirmed `retain`, `doctor`, `disk` and exactly one built-in `restart` in the default/private menus of all four configured bots; no live command execution was triggered.
- Feature docs: none — small menu-only change; this entry is the complete maintenance contract

### 10. Custom hosted STT provider

Status: active; plugin-owned boundary (2026-08-30)

Date: 2026-05-22; Qwen Audio 3.0 update 2026-08-01; custom keyword
context 2026-08-02; moved to the official transcription-provider plugin seam
2026-08-30

Files:

- `plugins/qwen_stt/plugin.yaml`
- `plugins/qwen_stt/__init__.py`
- `tools/transcription_tools.py` (generic plugin dispatch only)
- `agent/transcription_registry.py` (generic plugin registry only)
- `tests/fork/test_custom_stt.py`
- `tests/fork/test_qwen_stt_plugin.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- Provides the existing `stt.provider: custom_api` behavior through the bundled
  `qwen-stt` plugin. The plugin supports generic OpenAI-compatible multipart and
  chat-completions endpoints plus Alibaba DashScope multimodal ASR, with
  `qwen-audio-3.0-asr-flash` as the Fork default.

What changed:

- Moved all `stt.custom_api` defaults, credential resolution, request
  construction, keyword/Prompt mapping, response parsing and error envelopes
  from `tools/transcription_tools.py` into `plugins/qwen_stt/__init__.py`.
- The plugin registers the historical Provider name `custom_api` through
  `PluginContext.register_transcription_provider()`. Existing `stt.provider`,
  `stt.custom_api`, `STT_CUSTOM_API_*` and `QWEN_API_KEY` configuration remains
  valid; no user STT configuration migration is required.
- Removed `custom_api` from the core built-in/reserved Provider sets and removed
  its special dispatch branch. `tools/transcription_tools.py` now reaches it only
  through Hermes' generic plugin dispatcher.
- Removed the custom STT schema/default block from core `DEFAULT_CONFIG`; the
  plugin owns mode-aware defaults while `load_config()` continues to preserve
  the user's `stt.custom_api` mapping.
- Core `DEFAULT_CONFIG` also follows upstream's strict selection behavior and
  does not seed `stt.provider`. Existing explicit `stt.provider: custom_api`
  remains authoritative and continues through the bundled plugin.
- Preserved generic multipart uploads, DashScope-style chat completions and
  `dashscope_multimodal`. The latter sends an ordered, de-duplicated keyword list
  and optional Prompt as an `input_text` context message immediately before the
  Base64 audio message, requests a non-SSE response and reads `output.text`.
- Preserved common response parsing, dotenv/API-key lookup, configuration-over-
  environment precedence, legacy endpoint mode inference and pre-request
  rejection of unsupported mode names.
- Added a public-boundary regression that enables the real bundled plugin through
  `PluginManager`, verifies `custom_api` registration and calls
  `transcribe_audio()` through the existing Gateway-facing path.

Why it matters:

- Qwen/custom STT remains behavior-compatible while vendor HTTP logic no longer
  lives in the high-churn 3,000+ line core transcription dispatcher.
- Future upstream merges only need to preserve the general plugin registration
  and dispatch seam; Qwen request semantics are reviewed in one isolated plugin.

Merge protection:

- Preserve `plugins/qwen_stt` and its registration name `custom_api`; do not
  restore Qwen/custom HTTP logic as a core built-in Provider.
- Preserve explicit `stt.provider: custom_api` behavior and do not silently fall
  back to another STT Provider when the plugin is unavailable.
- Preserve `api_key_env` lookup through `get_env_value()` so keys in
  `~/.hermes/.env` work.
- Preserve the Qwen Audio 3.0 configuration shape: `QWEN_API_KEY`, model
  `qwen-audio-3.0-asr-flash`, base URL `https://dashscope.aliyuncs.com`, endpoint
  `/api/v1/services/aigc/multimodal-generation/generation`, and
  `dashscope_multimodal` mode.
- Preserve `stt.custom_api.prompt`/`keywords` and the DashScope `input_text`
  context mapping; do not move keywords into the audio item or send an empty
  context message.
- Preserve the generic plugin dispatcher in `tools/transcription_tools.py` and
  the registration hook in `agent/transcription_registry.py`; Provider-specific
  behavior belongs in the plugin.

Verification:

```bash
./venv/bin/python -m pytest tests/fork/test_custom_stt.py tests/fork/test_qwen_stt_plugin.py tests/tools/test_transcription.py tests/tools/test_transcription_dotenv_fallback.py tests/hermes_cli/test_config.py tests/gateway/test_stt_config.py -q -o 'addopts='
./venv/bin/python -m py_compile plugins/qwen_stt/__init__.py tools/transcription_tools.py agent/transcription_registry.py
```

Feature docs: none — this focused Provider plugin is fully described here.

Upstream status: fork-only plugin; generic registration/dispatch seam is upstream.

### 11. Custom Qwen/DashScope TTS provider

Status: removed on user request (2026-08-30); do not revive

Date introduced: 2026-05-28; removed 2026-08-30

Current files:

- `tests/fork/test_custom_tts_removed.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- The entire core `custom_api` TTS Provider was removed, including both the
  Qwen/DashScope multimodal mode and the generic custom HTTP `/audio/speech`
  mode. The default Profile now uses the upstream Edge Provider and no longer
  contains a `tts.custom_api` block.

What was removed:

- `custom_api` from `BUILTIN_TTS_PROVIDERS`, Provider length limits,
  `agent.tts_registry` reserved names, availability detection, synthesis
  dispatch and hard-coded Opus routing.
- Qwen/custom TTS defaults, configuration resolution, request construction,
  bounded response parsing, Base64/URL audio extraction and active Fork tests.
- The old `tests/fork/test_custom_qwen_tts.py` active behavior suite.

Why it matters:

- The user no longer needs this feature. Removing the complete maintenance unit
  eliminates recurring merge work in the high-churn TTS tool instead of leaving
  disabled dead code or a partial generic mode.

Merge protection:

- Do not restore `custom_api` as a core/native TTS Provider during conflict
  resolution or from older Fork history.
- Do not restore Qwen/DashScope defaults, `tts.custom_api`, generic custom HTTP
  TTS, Qwen-specific Opus routing, or the deleted active behavior tests unless
  the user explicitly requests the feature again.
- Keep the removal regression: the core TTS module must not contain the removed
  Provider name, and `agent.tts_registry` must not reserve it.

Verification:

```bash
./venv/bin/python -m pytest tests/fork/test_custom_tts_removed.py tests/agent/test_tts_registry.py tests/tools/test_tts_plugin_dispatch.py tests/tools/test_tts_command_providers.py tests/tools/test_tts_opus_routing.py tests/tools/test_tts_max_text_length.py -q -o 'addopts='
```

Feature docs: none — historical removal is recorded here to prevent revival.

Upstream status: reverted Fork-only feature.


### 12. Official context replay and retained Codex prompt-cache routing

Status: placement/replay adopted from fixed upstream; independent Fork cache routing retained

Date: 2026-06-16, restored 2026-07-22; upstream routing merged 2026-08-08;
LCM request-context placement 2026-08-15

Current owner decision (2026-10-29; supersedes historical isolation rules below):

- Use fixed upstream `cf6623e43359ed87b145dd7f4db9596747535ef0` context placement and exact-content replay. Recalled memory and plugin context follow the user message; GPT does not receive a memory-specific `developer` item.
- String turns retain clean display content plus the exact sent `api_content` for same-turn stability, persistence and later replay. Multimodal turns use upstream's durable appended context part. Gateway notes and plugin content continue through the official prologue; an old plugin `target=request_context` dictionary still contributes its context through the standard hook.
- Main requests, max-iteration summaries, transcript flushing, Gateway history, rewrites and token estimation follow the same official replay contract. Do not restore current-turn-only stripping or rewrite-time exclusion. Keep upstream safeguards that discard a sidecar when the underlying content was deliberately rewritten.
- `fork_features/request_context.py` and its exclusively request-only policy tests are retired. Provider-specific, long-task recovery and manual Request Fork tests now cover user suffix/replay; independent OOB steer tests are retained.
- `fork_features/prompt_cache_routing.py` and the cache behavior described next are independent and remain unchanged by this decision. `fork_features/request_fork` is the separate provider-native compression-checkpoint service; preserve physical capture/freeze and prefix reuse rather than treating it as the retired recall-isolation container.
- Hindsight's query preparation, previous-assistant and turn identifiers are preserved under the separate owner decision in entry 9. Context placement and recall strategy remain independent maintenance units.

Codex Responses cache routing:

- The physical Hermes `session_id` remains distinct from the logical cache
  scope.
- Logical scope priority is the stable Gateway `_gateway_session_key`, then the
  root returned by compression-only lineage. Branch and delegate parent links
  do not merge cache scope. If lineage lookup is unavailable or fails, routing
  falls back to the physical session id.
- Known ordinary non-compression sessions use upstream's bounded,
  content-addressed `prompt_cache_key` derived from physical session scope,
  static instructions, and tool schema, including the 64-character hardening.
  Recurring Cron fire timestamps are removed from the physical cache scope so
  different runs of the same job share a stable key while different jobs remain
  isolated.
- Codex backend HTTP routing is:
  - `session_id` = raw physical Hermes session id
  - `thread-id` = logical/bounded `prompt_cache_key`
  - `x-client-request-id` = logical/bounded `prompt_cache_key`
- Both cache-routing headers mirror the effective body `prompt_cache_key`.
  Explicit top-level overrides take precedence over an `extra_body` spelling;
  an extra-body-only override still becomes the effective key. Only non-empty
  string overrides qualify, so malformed top-level values cannot shadow a valid
  extra-body key. The duplicate extra-body field is removed before the SDK
  builds the request, so body and headers cannot diverge during merge.
- Do not restore the obsolete `session-id` spelling.

Primary files:

- `agent/agent_init.py`
- `hermes_state_messages.py`
- `tests/agent/test_turn_finalizer_cleanup_guard.py`
- `tests/hermes_state/test_hermes_state.py`
- `fork_features/prompt_cache_routing.py` (Fork scope/header policy)
- `agent/turn_context.py` (`build_turn_context` collection and
  `build_api_messages` request-copy application seam)
- `agent/conversation_loop.py` (official correction sidecars and independent request-freeze boundary)
- `agent/turn_iteration_prep.py` (current-user index re-anchoring after repair)
- `agent/turn_request_assembly.py` (MoA reference/aggregator request view)
- `agent/codex_responses_adapter.py`
- `agent/chat_completion_helpers.py` (summary/cache seam)
- `agent/model_metadata.py`
- `agent/session_persistence.py`
- `agent/turn_finalizer.py`
- `agent/transports/codex.py` (one routing-policy call)
- `run_agent.py`
- `gateway/run.py`
- `gateway/session_transcript.py`
- `gateway/slash_commands.py`
- `hermes_cli/cli_commands_mixin.py`
- `hermes_state.py` / `hermes_state_messages.py` (official sidecar persistence/replay; independent transcript options decided separately)
- `tests/agent/test_api_content_sidecar.py`
- `tests/agent/test_model_metadata.py`
- `tests/agent/test_gateway_turn_sidecar.py`
- `tests/agent/transports/test_codex_transport.py`
- `tests/gateway/test_replay_entry_fields.py`
- `tests/agent/test_steer.py`
- `tests/agent/test_turn_finalizer_iteration_limit_exit.py`
- `tests/agent/test_run_agent_codex_responses.py`
- `tests/agent/test_codex_app_server_integration.py`
- `tests/agent/test_codex_request_only_memory_context.py`
- `tests/fork_features/test_long_task_continuity_recovery.py`

Merge protection:

- Preserve upstream exact sent-content persistence and cross-turn/summary replay, including string, multimodal, active correction and early-result paths. No GPT memory-specific developer slot.
- Preserve plugin recovery content collection and Hindsight recall preparation. Independent recall-policy and plugin-lifecycle conflicts require their own owner decision.
- Keep MoA reference and aggregator context available through the current API-bound user view.
- Do not merge delegate or branch cache scope merely because `parent_session_id` is present. Preserve the independent cache-routing priority, explicit-key rules, physical/logical split and upstream content-addressed key hardening until separately decided.
- Preserve the model-visible `hindsight_retain` tool, generic `/undo`, multi-account routing and official lifecycle improvements. Do not revive the retired provider-owned `/retain` chain; the config-defined Quick Command remains independent.

Historical implementation references (not current placement rules or candidate validation):

- `ce52975c27` introduced the fork's Codex developer-item support for
  request-only memory context.
- `ca60311b33` is a useful current-turn placement reference, but its replay of
  prior developer-memory slots is intentionally not restored.
- `a19af2e5a2`, `9a3a8e18d0`, `4d39a603d1`, and `bafa2360dc9` document the
  stable cache scope, physical/logical header split, and corrected `session_id`
  spelling that this restoration adapts to current upstream code.

Verification after the 2026-07-22 restoration:

- The 2026-08-15 LCM request-context change was observed RED before production
  edits: OpenAI/Codex Responses still put LCM guidance in user content, and the
  host had no separate non-Responses fallback channel (`2 failed, 1 passed`).
  After repair, the focused request-only, Codex/OpenAI-API, MoA, Gateway,
  tool-loop, next-turn, max-summary, timeout-parity, and finalizer suite reported
  `141 passed`. Ruff, `py_compile`, and `git diff --check` also passed.
- Initial RED before production edits: `14 failed, 1 passed`, covering sidecar
  stamping, replay, multimodal mutation, summary replay, and Codex header
  separation.
- Final semantic review found two gaps not covered by that first rebaseline:
  current-turn Codex developer placement (`3 failed`) and obsolete
  `session-id` removal (`1 failed`). Both were observed RED before their
  production fixes.
- Focused request-isolation, Codex transport/runtime, app-server, Gateway replay,
  prompt-tail, state compatibility, syntax, and whitespace validation:
  `335 passed`; `git diff --check` and `py_compile` also passed.
- Adjacent compression, replay cleanup, chat-completions, branch/resume/undo,
  compression-lineage, and multi-Telegram regression suite: `389 passed`
  (`7` third-party deprecation warnings).
- Independent pre-commit review then found two request shapes missing current
  context: MoA auxiliary calls and the max-iteration forced summary. Focused RED
  reproduced all three provider shapes (`3 failed`): MoA, chat-completions
  summary, and Codex summary. After repair, an end-to-end
  `run_conversation → turn_finalizer → summary` regression also passed. The MoA
  regression executes the real `aggregate_moa_context()` consumer path and
  separately captures the rendered reference request and aggregator synthesis
  request; it does not mock the function under test.
- Post-repair request-only/Codex/MoA/turn-finalizer suite: `239 passed`.
  Existing `TestHandleMaxIterations`: `18 passed`. A final main-agent gate review
  then reproduced a stale-index defect after message repair moved the current
  user: the forced summary attached context to its synthetic summary request
  instead (`1 failed`). Synchronizing the loop's latest re-anchored index into
  the ephemeral `TurnContext` made the end-to-end regression pass. The final
  expanded focused suite, additionally covering Codex transport, Gateway replay,
  prompt-tail, and state compatibility, reported `408 passed`. The adjacent
  regression suite remained `389 passed` with the same `7` third-party
  deprecation warnings; `git diff --check` and `py_compile` passed.

- The 2026-08-30 fourth-batch boundary migration was observed RED before the
  policy modules existed (`ModuleNotFoundError` for
  `fork_features.prompt_cache_routing`). After migration, direct old/new
  comparisons matched for 720 request-placement combinations, 16 content
  combinations, 24 logical-scope cases, and 8 Codex body/header routing cases.
- Current canonical focused command, rerun on 2026-08-31:

  ```bash
  scripts/run_tests.sh tests/fork_features/test_request_context_policy.py tests/fork_features/test_long_task_continuity_recovery.py tests/agent/test_api_content_sidecar.py tests/agent/test_model_metadata.py tests/agent/test_gateway_turn_sidecar.py tests/agent/transports/test_codex_transport.py tests/gateway/test_replay_entry_fields.py tests/agent/test_run_agent_codex_responses.py tests/agent/test_codex_app_server_integration.py tests/agent/test_codex_request_only_memory_context.py -q
  ```

  Result: `345 passed`, `0 failed` across `10` files.
- The historical direct-pytest pre-review focused request-only, Codex, Gateway
  replay, app-server, long-task request-context, transport, and summary suite
  reported `382 passed` with `7` third-party deprecation warnings. The adjacent
  MoA, Fork, compression, replay, Session/branch/Undo, lineage, and state suite
  reported `1155 passed` plus `4` existing failures; a detached clean `HEAD`
  reproduced all four failures exactly, so they are not part of this maintenance
  unit.
- Independent `xai-oauth/grok-4.6` `xhigh` read-only review returned `PASS`
  with `0` blocking findings. Its only applicable non-blocking finding was the
  missing boundary-test entries in this section's Primary files; both entries
  were added before commit.

Upstream status: intentional fork divergence from persistent `api_content`
replay; compatible upstream schema and content-addressed key hardening retained.


### 13. Multi Telegram bots in one profile (retired)

- ID: `F-telegram-multi-account` (historical stable ID retained)
Status: obsolete
- Depends on: none
- Source boundary: logical-only

Intent / decision:
- Removed by user decision on 2026-10-08: one Bot per Profile replaces the unused
  same-profile shared configuration/memory arrangement. Reducing update/merge
  maintenance is the purpose; this is an accepted behavior change, not a claim
  that Profiles implement cross-Bot `/resume`.
- Extra-token discovery, named-adapter lifecycle/reconnect, `SessionSource.account_id`,
  account-key generation, cross-Bot route transfer, and dedicated old-behavior tests
  are deleted. Ordinary same-profile `/resume`, single-Bot Telegram and official
  multi-Profile routing remain supported. Existing single-Bot text/local-file
  reconnect handoff in `plugins/platforms/telegram/adapter.py` is retained without
  any named-account dependency; `tests/gateway/test_telegram_send_reconnect_wait.py`
  covers the preserved attachment behavior.
- Profile configuration, historical messages and retained memories remain intact.
  The user also explicitly retired leftover route-rejection checks: old activity
  was closed and old active routing entries/mirrors removed once, rather than
  maintaining account-aware compatibility code. Explicit ordinary history access
  remains available; old Bot routes are no longer a supported input format.

Files / touchpoints:
- Former named-account hooks in Gateway configuration, sessions, adapter lifecycle,
  notification/recovery and Kanban producers/consumers are removed, including the
  temporary retirement-only checks. No replacement runtime module is introduced.
- `gateway/delivery_ledger.py`, `gateway/run_startup.py` — the extra per-session
  delivery predicate and all its callers are removed, including its additional
  query column. Ordinary upstream platform/Profile claiming, retry deadlines and
  unsent-claim refunds remain; offline timed retries follow the ordinary scheduler.
  The independent reset/superseded-obligation protection is preserved.
- `tests/fork/test_telegram_account_retirement.py` verifies single-token discovery,
  imports without the deleted package, Profile keys and closed-history preservation.
- `tests/gateway/test_delivery_flood_invariants.py` verifies offline scheduling,
  flood/backoff waits, unsent budget refunds and own-Profile reconnect delivery.
- Ordinary Telegram/Profile, reconnect, lifecycle and notification suites protect
  current behavior; account-independent single-Bot reconnect remains supported.

Merge decision:
- Preserve when: keeping this obsolete decision prevents reintroduction of the
  discarded feature; preserve current single-Bot and Profile behavior.
- Drop when: any old named-account implementation or retirement-only compatibility
  check resurfaces during a merge. Historical records alone are not a reason to
  restore account-aware runtime code.
- Ask user when: a proposal would revive the feature, delete historical content,
  change other Profile services, or restore cross-Bot `/resume`.
- Do not resurrect the deleted Fork package or its old merge-protection contract.

Verification:
```bash
scripts/run_tests.sh tests/fork/test_telegram_account_retirement.py tests/gateway/test_resume_command.py tests/gateway/test_background_process_notifications.py tests/gateway/test_platform_reconnect.py tests/gateway/test_restart_notification.py tests/gateway/test_multiplex_transport_matrix.py tests/gateway/test_multiplex_served_profile_parity.py tests/gateway/test_delivery_ledger.py tests/gateway/test_delivery_flood_invariants.py tests/gateway/test_kanban_notifier.py -q -o 'addopts='
```

- Upstream status: reverted by user decision; official Profiles accepted as the
  replacement workflow with the explicit loss of same-profile multi-Bot behavior.
- Last validated: Fork removal based on `252be9b385`; merged upstream baseline
  `58c896ea4ebaff5425a068f461b6c6fedadb8b40`. Local upstream reference
  `a28a5d03a9fa60418db5f44f3436fa2aa029c8f2` was inspected, not merged.
- Feature docs: `docs/chantxu64/multi-telegram-accounts/README.md`.
- Historical implementation and contracts remain in Git; append-only evidence:
  `docs/chantxu64/multi-telegram-accounts/changes.jsonl`.

### 15. Telegram tool-progress literal-text rendering

Status: policy extracted to `fork_features` (2026-08-30)

Date: 2026-07-16; boundary refactored 2026-08-30

Files:

- `gateway/run_turn.py`
- `fork_features/telegram_tool_progress.py`
- `gateway/run.py`
- `gateway/run_turn_runner.py`
- `gateway/run_turn_progress.py` — fixed-official relocated progress owner; Fork terminal/literal formatting adaptation
- `plugins/platforms/telegram/adapter.py`
- `tests/fork/test_telegram_tool_progress_literal_text.py`
- `tests/gateway/test_run_progress_topics.py`
- `tests/gateway/test_telegram_rich_messages.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- Every Telegram tool-progress bubble treats dynamic tool arguments as literal
  text. Terminal also retains the fork's compact one-line status style instead
  of a fenced Markdown command block.

What changed:

- `fork_features/telegram_tool_progress.py` owns the Telegram-only metadata
  decision. It copies Telegram metadata before adding `plain_text=True` and
  returns every non-Telegram metadata object unchanged.
- `GatewayRunner` and `TurnRunner` keep progress creation, accumulation, topics,
  reply metadata, edits, rollover, typing, approvals, and final replies. The
  progress metadata boundary calls the Fork policy locally in `_run_agent_progress_threading`;
  no global `gateway.run` alias or duplicated old progress methods are needed.
- Current sync: follow the official relocated `GatewayTurnProgressMixin` rather than retaining old overriding methods on `TurnRunner`. Keep the official new lifecycle/status publication and non-Telegram formatting. Apply Telegram no-fence behavior to the new verbose argument formatter too.
- The Telegram adapter bypasses both rich-message delivery and MarkdownV2
  conversion for that marker, including finalized accumulated bubbles and
  overflow continuations. Regexes, code fragments, URLs, backticks, pipes, and
  spoiler-like tokens therefore display literally.
- A fork-protection test keeps the Telegram-only metadata contract and literal
  send/edit behavior visible during future upstream merges.
- `TurnRunner` excludes Telegram from the generic fenced terminal-block path.
  Telegram terminal command previews normalize whitespace and use the shared
  localized friendly label (for example, `💻 运行命令 set -euo pipefail ...`).
  Disabling friendly labels retains `terminal:`, and multi-line shell commands
  remain one persistent literal status line. This does not alter upstream-only
  tools' fallback labels or the technical verbose-mode format.
- Other Markdown-capable platforms retain their existing fenced terminal
  progress rendering, including full-command verbose mode and consecutive-call
  header collapsing.

Why it matters:

- Tool previews contain machine-generated arguments. A regex beginning with
  triple backticks can open a code block, and paired pipes can create Telegram
  spoiler/blur styling; accumulating several progress lines can make such
  delimiters interact across a single edited bubble.

Merge protection:

- Keep the Telegram-only tool-progress metadata decision in
  `fork_features/telegram_tool_progress.py`; do not move the platform branch
  back into `gateway/run.py`. Keep generic `plain_text` rendering in the
  Telegram adapter.
- Keep the Fork-owned behavior tests that pass Terminal progress through
  `TurnRunner` and assert Telegram emits no fenced block in normal or verbose
  mode. Generic fenced-block tests must use a non-Telegram Markdown platform.
- Preserve when: Telegram tool-progress still routes dynamic arguments through
  a Markdown or rich-message parser without an equivalent literal-text guard.
- Drop when: upstream supplies equivalent all-tool Telegram literal delivery
  with coverage for normal sends, edits, and overflow continuation.
- Ask user when: upstream introduces a platform-wide message-kind or
  per-tool-display system with different progress metadata semantics.

Verification:

```bash
scripts/run_tests.sh tests/fork/test_telegram_tool_progress_literal_text.py tests/gateway/test_run_progress_topics.py tests/gateway/test_telegram_rich_messages.py
.venv/bin/python -m py_compile fork_features/telegram_tool_progress.py gateway/run.py gateway/run_turn_runner.py plugins/platforms/telegram/adapter.py tests/fork/test_telegram_tool_progress_literal_text.py tests/gateway/test_run_progress_topics.py tests/gateway/test_telegram_rich_messages.py
git diff --check
```

Feature docs: none — a Fork metadata policy, a local Gateway metadata call, relocated progress formatting, generic adapter rendering, and focused runtime contracts define this behavior. Current sync component tests exercise the actual new formatter and literal send/edit/UTF-16 overflow paths with fake API boundaries; the full GatewayRunner metadata/topic gate remains pending on an independent reset-command conflict.

Upstream status: fork-only.

### 17. Self-contained Clarify decision cards

Status: policy extracted to `fork_features` (2026-08-30)

Date: 2026-07-16; boundary refactored 2026-08-30

Files:

- `apps/desktop/src/store/clarify.ts` — upstream choice validation and recommendation metadata for the decision card.
- `apps/desktop/src/components/assistant-ui/clarify/index.tsx` — desktop rendering of the card.
- `fork_features/clarify_decision_card.py`
- `tools/clarify_tool.py`
- `gateway/run_turn_runner.py`
- `hermes_cli/cli_modal_mixin.py`
- `tui_gateway/agent_callbacks.py`
- `tui_gateway/server.py`
- `tests/fork_features/test_clarify_decision_card.py`
- `tests/tools/test_clarify_tool.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- Clarify tool calls must carry enough context in the rendered question for the
  user to make the decision without unseen or earlier assistant prose.

What changed:

- `fork_features/clarify_decision_card.py` owns the self-contained,
  decision-first, scope/impact/recommendation, and standalone-choice guidance.
- `tools/clarify_tool.py` keeps the official batch Schema and one pure
  `apply_decision_card_policy` call. Canonical choices remain unchanged strings;
  the first-choice recommendation is separate callback metadata.
- Direct policy transformation tests live with `fork_features`; the Host test
  file retains rendered Schema, callback and registry integration coverage.
  Moving the policy tests does not replace Host integration with policy-only tests.
- Applying the policy returns a deep copy and extends the official
  `questions[]` shape additively without changing that API.
- Action and approval questions must briefly state the current situation,
  proposed action and scope, material impact or trade-off, and a recommendation
  when one exists.
- References such as `above`, `earlier`, or `the recommended scope` cannot stand
  in for the omitted context.
- Selectable answers remain separate `choices`. Gateway, CLI and TUI callbacks
  receive the recommendation index separately and add the display label only at
  their rendering boundary, so callback values and returned answers stay clean.

Why it matters:

- A real Clarify call asked whether to apply “the recommended scope” while its
  assistant message contained no visible prose. The user could not know what
  was being approved and had to ask for the recommendation separately.

Merge protection:

- Keep Fork decision-card text and composition logic in
  `fork_features/clarify_decision_card.py`; the Clarify tool may retain only its
  base Schema and one policy application call.
- Preserve when: upstream Clarify guidance still permits context-dependent
  questions that messaging surfaces can render alone.
- Drop when: upstream supplies an equivalent or stronger self-contained
  decision-card contract while keeping choices independently selectable.
- Ask user when: upstream replaces question text with structured context,
  impact, recommendation, or approval fields. Upstream's current `questions[]`
  container alone is already supported by the policy and does not justify
  moving the Fork text back into core.

Verification:

```bash
.venv/bin/python -m pytest tests/fork_features/test_clarify_decision_card.py tests/tools/test_clarify_tool.py -q -o 'addopts='
.venv/bin/python -m py_compile fork_features/clarify_decision_card.py tools/clarify_tool.py tests/fork_features/test_clarify_decision_card.py tests/tools/test_clarify_tool.py
git diff --check
```

Feature docs: none — a Fork policy module, one Schema composition seam, and
behavior contracts fully define the unchanged user-visible guidance.

Upstream status: fork-only.

Upstream sync `90d6b98fd86d20981ee06ddd5b7d93e4320f26a4` (2026-11-06): upstream
now passes a prose display copy (bidi/padding surfaced via
`redact_approval_display`) to every surface and maps the picked display choice
back to the raw choice. The merged `clarify_tool` keeps that display copy and
mapping but leaves `choices` unlabelled; renderers still add "(Recommended)"
from `recommended_index`, so the label is never doubled.
`tests/agent/test_approval_display_sanitize.py` asserts this Fork contract.
`_result` combines upstream display mapping with entry 19's
`ClarifyResponsePayload` unwrapping and the optional question `id`.

### 18. Explicit browser tab selection (official browser_exec adaptation)

- ID: `browser-explicit-tabs` (same maintenance unit as former entry 18)
- Status: active
- Depends on: none
- Source boundary: logical-only

Files / touchpoints:
- `fork_features/browser_target_selection.py` — prepare read-only tab listing or confirmed native-target execution for the official harness.
- `tools/browser_use_cli.py` — optional `tab_id` schema, registry forwarding and shared-browser policy seam.
- `tests/fork/test_browser_target_selection.py` — missing selection, existing/new targets, failure stops and real host-function/registry seams with isolated I/O.
- `tests/tools/test_browser_use_cli.py` — official browser behavior and connected/shared routing regressions.

Retired files / behavior:
- `fork_features/browser_tabs.py`, `fork_features/browser_tabs_chrome.py`, `fork_features/browser_daemon.py` — legacy agent-browser driver, short IDs, daemon-generation tracking and Chrome-window display; do not restore.
- `tests/fork/test_browser_tabs.py`, `tests/fork/test_browser_daemon_generation.py` — replaced for the confirmed page-protection intent, not claimed to be one-for-one coverage of retired driver internals.
- `fork_features/browser_first_navigation.py`, `tests/fork/test_browser_first_conversation_tab.py` — previously retired; do not restore.
- Old built-in navigation/click/snapshot/tab tools and their deleted upstream support modules are replaced by the official `browser_exec` implementation.

Intent / invariants:
- The original pain is an agent navigating without inspecting/selecting the browser target and overwriting a page the user needs to retain. Native IDs, short IDs and daemon generations are means, not acceptance goals.
- Use the official browser-harness/Browser Use engine while retaining connection to the user's configured local Chrome CDP endpoint. Do not change the installed browser or live configuration during candidate preparation.
- On a connected/shared browser, omitting `tab_id` sends only fixed read-only tab-list code to the harness; the supplied model payload is not executed. This applies to both default and named sessions.
- An exact native `targetId` from the list selects that existing target before the payload. `tab_id="new"` explicitly creates a fresh blank target, never silently reusing an existing blank page.
- Missing/closed targets, creation failure, switching failure or mismatched selection confirmation stop before the payload; there is no fallback to the current or first page.
- Each batch states its intended target. Model code must not switch to an unrelated existing target inside the batch. This policy guards the normal tool entry, not arbitrary Python as a security sandbox or all raw CDP/terminal access.
- Per-session private browsers keep the official default behavior when no target is supplied; explicit targets are still honored if supplied.
- Keep official URL, credential, lease, backend routing, screenshot and lifecycle policies. Do not restore the old driver merely to keep obsolete tool signatures.

Merge decision:
- Preserve the explicit-selection barrier while upstream can execute against a shared existing page without one.
- Drop the Fork seam only when upstream covers the page-protection behavior and the user accepts its replacement.
- Ask before weakening page protection, changing the local Chrome connection or introducing a different user-visible browsing policy.

Verification:
```bash
python tests/fork/test_browser_target_selection.py
# After the shared-core merge is resolved, run this file and the affected official
# browser-use/CDP/routing/security tests through scripts/run_tests.sh.
# Real smoke must use a disposable Chrome profile: seed retained pages, attempt
# blind navigation, explicitly select/new, repeat across named/default sessions,
# close a selected target and fail selection; retained page URLs must stay intact.
```

- Upstream status: partially upstreamed — `cf6623e43359ed87b145dd7f4db9596747535ef0` supplies the official browser replacement; its named/shared own-tab preamble excludes default sessions and continues after initialization failures.
- Validation status: candidate stdlib policy and isolated real-host-function/registry seam tests pass. Normal package imports, affected pytest suites and actual harness/Chrome behavior are pending; do not claim deployment readiness.
- Historical evidence: the previous legacy-driver contract was validated on `8172ebab6b4f11a42f5b3ab17bb625b78d2f57df`; that evidence does not validate the replacement engine.
- Upstream sync `90d6b98fd86d20981ee06ddd5b7d93e4320f26a4` (2026-11-06): upstream `browser_exec` gained a fitted default socket dir, a periodic owned-daemon heartbeat (`agent.periodic_scheduler`) and native screenshot results. The Fork AST-extracted test fixture stubs those helpers; the Fork target-selection behavior itself was unchanged.
- Feature docs: none — this bounded contract and focused tests define the unit.


### 19. Clarify attachment replies preserve media paths

Status: policy extracted to `fork_features` (2026-08-30); owner confirmed preservation and new-host adaptation in the current isolated sync

Date: 2026-07-28; boundary refactored 2026-08-30

Files:

- `fork_features/clarify_attachment_reply.py`
- `gateway/run_inbound.py`
- `tools/clarify_gateway.py`
- `tools/clarify_tool.py`
- `tests/fork/test_clarify_attachment_reply.py`
- `tests/gateway/test_clarify_active_session_bypass.py`
- `tests/tools/test_clarify_gateway.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- A pending Gateway Clarify preserves attachment paths as separate response
  context without corrupting the user's canonical text or selected choices.

What changed:

- `fork_features/clarify_attachment_reply.py` owns the three-way reply
  disposition (pass through, retain pending, resolved) and wraps canonical
  answers with separate attachment context only after successful normalization.
- The Gateway retains authorization, control/update precedence, pending-entry
  lookup, audio transcription, agent-visible media placeholder construction,
  logging, and typing restoration. Its Clarify block now prepares those inputs
  and makes one `resolve_pending_clarify_reply` policy call.
- `tools/clarify_gateway.py` retains numeric, label, and multi-select
  normalization, then uses one `attach_clarify_response_context` call. Thus
  `user_response` keeps its original string/list shape.
- `ClarifyResponsePayload` carries the canonical response and optional context
  through the blocking callback. `clarify_tool` exposes that context as a
  separate `response_context` field only when an attachment was present.
- Preserve official invalid-selection retry, prose-cancellation and native-card retirement behavior. A retiring native card displays only the canonical answer, never the attachment payload object or its internal representation; the model still receives the separate attachment context. The real call is local to `GatewayInboundMixin`; no unused `gateway.run` function alias is required.
- Clarify media placeholders translate host cache paths with
  `to_agent_visible_cache_path()`, so Docker-backed agents receive mounted
  `/root/.hermes/cache/...` paths rather than unreadable host paths.
- Open-ended Clarifies accept text-plus-media and media-only replies. Typed
  choice replies can carry media without changing the selected option. A
  choice prompt with media but no actual selection remains unresolved.
- Text-only replies, native button callbacks, slash-command bypass, timeout,
  and existing queue/vision placeholders remain unchanged.

Why it matters:

- Without the media context, an agent asked to “use this attachment” may search
  the filesystem and pick a stale file. If media is concatenated before choice
  parsing, numeric and multi-select answers stop resolving; if host paths are
  exposed to a Docker agent, the correct file is still unreadable.

Merge protection:

- Keep empty-audio retention, slash bypass, attachment-aware resolution, and
  response-context wrapping in `fork_features/clarify_attachment_reply.py`;
  do not move those Fork decisions back into `gateway/run_inbound.py` or concatenate
  media context before `tools/clarify_gateway.py` normalizes the response.
- Preserve until upstream's pending-Clarify interception carries agent-visible
  attachment paths in a field separate from canonical choice/text responses.
- Do not move this after normal media processing: the active agent is blocked
  waiting for the Clarify answer, so the early interception must retain the
  media context itself.
- Preserve the string-only callback path when no attachment is present, so
  native platform button adapters remain backward compatible.

Verification:

```bash
.venv/bin/python -m pytest tests/fork/test_clarify_attachment_reply.py tests/gateway/test_clarify_active_session_bypass.py tests/tools/test_clarify_gateway.py tests/tools/test_clarify_tool.py -q -o 'addopts='
.venv/bin/python -m py_compile fork_features/clarify_attachment_reply.py gateway/run_inbound.py tools/clarify_gateway.py tests/fork/test_clarify_attachment_reply.py tests/gateway/test_clarify_active_session_bypass.py tests/tools/test_clarify_gateway.py
git diff --check
```

Feature docs: none — a Fork policy module, two thin host seams, and runtime
contracts define this narrow authenticated Gateway interception behavior.

Current sync validation: policy/tool suites and a real inbound-method component test pass. The component test uses fake surrounding media/adapter boundaries and is not a full GatewayRunner busy-route proof; that host suite remains pending until the independent shared-source conflicts are resolved. The pre-existing regression nodeids are actually collected and retained.

Upstream status: fork-only.


### 20. Credential cooldown intentional-clear persistence

Status: reverted

Date: 2026-07-28
Reverted: 2026-08-31

Decision:

- The user chose current upstream behavior as authoritative and explicitly
  retired the Fork's stricter intentional-clear semantics.
- Removed the Fork's older 30-minute per-entry Codex probe, its persisted
  `codex_probe_at` state, the generation-matched
  `status_clear_preconditions` writer extension, and the Fork-owned Codex pool
  regression file.
- Retained upstream's `_codex_quota_restored_upstream()` probe,
  `clear_codex_pool_quota_cooldowns()` persistence path, stale-snapshot merge
  protection, and current upstream issue `#43747` regressions.
- The timestamp fixture adjustment originally committed beside this feature is
  unrelated merge compatibility and remains unchanged; it is not part of this
  active maintenance unit.

Merge protection:

- Do not resurrect the retired Fork probe, `codex_probe_at`, or
  generation-matched writer API during future merges. Follow upstream unless
  the user makes a new behavior decision.

Verification:

- A structural retirement check failed before the edit on nine Fork-specific
  references and passed after removal.
- Canonical upstream quota-probe, credential routing, credential-pool, and
  stale-snapshot merge suites passed: `86 passed, 0 failed`.
- `git diff --check` and Python syntax checks passed.

Upstream status: upstream-equivalent accepted at upstream `main`
`26350357d76e4508c8df9304a3374bdc5a6f6220`.


### 30. Plugin-state compare-and-set

Status: active

Date introduced: recorded 2026-09-20 during the upstream-sync audit; the code predates this entry.

- ID: `fork-plugin-state-cas`
- Depends on: none
- Source boundary: logical-only — one method on the existing upstream runtime store

Files:

- `hermes_cli/plugins_state.py` — `compare_and_set(key, *, expected, value)` writes only when the
  on-disk value still equals `expected`, via `utils.atomic_json_write`. A stale expected value is
  rejected instead of clobbering a concurrent writer's state.
- `tests/fork_features/test_plugin_state_cas.py` — pins the stale-expected rejection.

Behavior contract:

- Returns True on a committed write, False when the stored value moved. Callers must treat False as
  "retry or abandon", never as success.

Upstream status: no equivalent at fixed review point `upstream/main@9573f44c`; upstream's store has
only unconditional writes.

Note: this entry was created because the 2026-09-20 sync found the file carrying Fork delta with no
index coverage. The behavior above is read from the code and its test; the original intent was not
recorded at the time and is worth confirming with the author.

### 21. Delivery-ledger session-reset boundary

Status: removed (retired in the current isolated upgrade candidate by explicit owner decision)

First implemented: 2026-07-29 (`65821a722d`)
Refactored: 2026-08-31 (`6eea446048`)

Original purpose:

- The owner reported that, after `/new` and a Gateway restart, a failed old answer
  arrived with the `Recovered reply` banner. The Fork marked pending old-route
  replies `superseded` at an explicit session reset, while preserving same-session
  crash recovery. This was an actual reported bug, not an inferred preference.

Current owner decision:

- After reviewing the original conversation and commits, the owner explicitly
  chose to drop this fix and follow the fixed official snapshot's recovery rules.
- Remove `fork_features/delivery_session_boundary.py`, its host call, its exclusive
  tests, `supersede_session_obligations`, and the Fork late-update guard.
- `gateway/delivery_ledger.py` and its upstream tests follow the fixed official
  implementation. The reset handler follows the official replacement-session
  lifecycle; unrelated approved memory-rewind/compression changes remain intact.
- Failed old answers are not specially retired by `/new` or `/reset` in this
  candidate. Official recovery, retry limits, and ordinary account/profile routing
  continue unchanged. No active ledger/database migration is performed.

Scope clarification:

- The TUI `/reset` alias and queued-display changes formerly listed here were
  reviewed separately. The owner chose official catalog-based `/reset` recognition
  and official legacy-busy display behavior too. Their two extra fallbacks are
  retired; `submissionCore.ts` and its suite match the fixed official source.
- The existing async new-session return is unchanged; neither UI choice authorizes
  removing unrelated completion/queue handling. Normal `/reset` catalog routing,
  titles, destination ownership and user-visible queue behavior are regression-tested.
- Candidate-only TUI dependencies were installed without lifecycle scripts or
  package/lockfile changes. The two temporary conformance probes were archived
  and removed before the formal UI suite and typecheck passed.
- Historical JSONL records remain append-only; they describe past verification,
  not current policy. Do not revive this retired fix from those records.

Verification:

- Temporary conformance probe first reproduced the remaining Fork API, then
  exercised the actual Gateway reset method with temporary SQLite and a fake
  session store for both `/new` and `/reset`: failed replies remain `failed`.
- The initial official ledger/reset/probe run passed; final adjacent results and
  intentional test retirements are recorded in the upgrade evidence/JSONL log.
- This is candidate source verification only, not deployment or a live restart.


### 22. Transport disconnect classification stays out of context compression

Status: active

Date: 2026-07-29

Files:

- `agent/error_classifier.py`
- `agent/conversation_loop.py`
- `tests/agent/test_error_classifier.py`
- `tests/agent/test_thinking_timeout_guidance.py`
- `tests/fork/test_transport_disconnect_classification.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- A status-less network or stream disconnect remains a retryable transport
  timeout regardless of session size; it no longer triggers context compression
  from token-count or message-count pressure alone.

What changed:

- Disconnect signatures such as `peer closed connection`, `server
  disconnected`, `unexpected eof`, and `incomplete chunked read` return
  `FailoverReason.timeout` with `should_compress=False` when no HTTP status is
  available.
- Removed the prior inference that a disconnect above 60% of the configured
  context window, above an absolute token threshold, or above a message-count
  threshold was evidence of `context_overflow`.
- Explicit provider context-overflow responses still return
  `FailoverReason.context_overflow` with `should_compress=True`.
- The existing generic HTTP 400 large-request heuristic and proactive pre-API
  context-size compression remain unchanged.
- Reasoning-model-specific timeout guidance remains a presentation/recovery
  layer after the common transport classification; it no longer changes the
  base classifier result.

Why it matters:

- A dropped connection proves that transport failed, but session size alone
  does not prove the provider rejected the request for excessive context.
- Misclassifying a network interruption as context overflow can start an
  unnecessary LCM compression cycle and ultimately report a misleading
  `Cannot compress further` result instead of the original network failure.

Merge protection:

- Preserve when: upstream still converts a status-less disconnect into context
  overflow based only on estimated tokens or message count.
- Drop when: upstream provides an equivalent separation between transport
  failures and explicit or locally confirmed context overflow, with regression
  coverage for both paths.
- Ask user when: upstream adds a typed provider/gateway signal that can reliably
  distinguish an oversized-request disconnect from an ordinary network drop.

Verification:

```bash
./venv/bin/python -m pytest tests/fork/test_transport_disconnect_classification.py -q -o 'addopts='
./venv/bin/python -m pytest tests/agent/test_error_classifier.py tests/agent/test_thinking_timeout_guidance.py -q -o 'addopts='
./venv/bin/python -m pytest tests/fork -q -o 'addopts='
./venv/bin/ruff check agent/error_classifier.py agent/conversation_loop.py tests/agent/test_error_classifier.py tests/agent/test_thinking_timeout_guidance.py tests/fork/test_transport_disconnect_classification.py
git diff --check
```

2026-07-29 verification results:

- Fork-owned disconnect contract: `5 passed`.
- Error-classifier and thinking-timeout suites: `257 passed`.
- Adjacent API recovery/failover suites: `169 passed`.
- Complete fork gate: `552 passed`, with 8 third-party deprecation warnings.
- Ruff, `py_compile`, and `git diff --check` passed.

Feature docs: none — this is a localized classifier/recovery-routing contract
covered by upstream-adjacent tests, a fork-owned regression suite, and this
merge note.

Upstream status: fork-only; current upstream still contains the disconnect plus
large-session context-overflow inference.


### 23. Auditable autonomous built-in memory governance

Status: Fork policy/audit isolated behind a Store transaction seam; active after
a process loads this version

Date: 2026-08-08; responsibility boundary refactored 2026-08-31

Files:

- `tools/memory_tool_store.py` — Fork-owned Store surface the governance context reads through:
  `read_entries_checked`, `read_target_entries_checked`, `sanitize_entries_for_snapshot` (threat
  scan), `preview_entries`, `path_for_target`, and the `transaction` / `_mutate` coordinator that
  makes an audited change atomic. Consumed by `background_review.build_memory_governance_context`.
- `agent/inline_tool_executors.py` — inline memory calls go through
  `fork_features.memory_governance.forwarded_memory_kwargs(args)`, so an inline invocation carries
  the same governance kwargs as the tool path.
- `tools/memory_tool.py`
- `fork_features/memory_governance.py`
- `fork_features/memory_audit.py`
- `agent/background_review.py`
- `agent/prompt_builder.py`
- `agent/tool_executor.py`
- `agent/agent_runtime_helpers.py`
- `tests/agent/test_prompt_builder.py`
- `tests/agent/test_memory_write_bridge.py`
- `tests/fork/test_memory_changelog_governance.py`
- `tests/fork_features/test_memory_governance_boundary.py`
- `tests/fork_features/test_memory_audit_store_receipts.py`
- `tests/agent/test_inline_tool_executors_memory_args.py`
- `tests/tools/test_memory_tool.py`
- `tests/tools/test_memory_tool_schema.py`
- `tests/fork_features/test_memory_patch_governance.py` — official substring patch routed through the existing audited transaction.
- `tests/tools/test_memory_patch_action.py`
- `tests/tools/test_memory_target_contract.py`
- `tests/tools/test_write_approval.py`
- `tests/agent/test_run_agent.py`
- `docs/chantxu64/memory-change-governance/README.md`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- Keep `MEMORY.md` / `USER.md` governance and exact per-change audit while
  adapting official storage fixes. An over-budget add must return the current
  on-disk entries, including facts committed by another session after the caller
  loaded its snapshot; this applies to both single and one-item batch adds.
- A refused over-budget add leaves memory bytes unchanged and creates no false
  successful-change audit event. Preserve the existing background write gates.

What changed:

- `MemoryStore` and its private file/lock implementation remain Host-owned.
  `MemoryStore.transaction(...)` exposes one stable coordinator-lock then
  target-lock transaction object. The Fork mutation path reaches private Store
  mutation and rollback state only through that Host-owned transaction; history
  and background context use public read-only Store readers. Fork mutation
  policy no longer imports `tools.memory_tool` or calls a bundle of private
  Store methods.
- `fork_features/memory_governance.py` owns reason/evidence and typed-deletion
  policy, exact trace/rollback orchestration, public memory Schema/Prompt policy,
  background live-context rendering, and the shared governance metadata field
  list. `fork_features/memory_audit.py` owns JSONL baseline/append/parse,
  merge-only lineage, threat scanning and the 8,000-character result bound.
- High-change Prompt/background/execution files now keep only thin composition
  or forwarding calls; the evaluated main Prompt, memory-review Prompt,
  combined-review Prompt and public Schema remain byte/value equivalent to the
  pre-refactor baseline.
- The public memory tool requires reason/evidence metadata, writes exact
  before/after events to profile-scoped `MEMORY_CHANGELOG.jsonl`, classifies
  removal as `safe`, `expired`, or `forced_capacity`, and groups batch operations
  with a transaction ID. The target lock remains held through journaling, and a
  checked disk snapshot is required before mutation. Journal failures roll back
  the write; if a non-cooperating manual writer changed the file again, the newer
  bytes are preserved instead of being erased by a stale rollback.
- Audit tracing consumes the Store's actual `replaced_entry` / `removed_entry`
  or 1-based batch receipt maps, not an independent `old_text` search. Preserve
  tolerant matching, whole-entry priority, approval-pinned targets, and sequential
  batch receipts. Missing/inconsistent receipts or a reconstructed final state
  different from the Store state enter the same audit-failure rollback path.
- Sequential and concurrent live dispatch both forward single-operation
  governance metadata.
- Background memory review receives only the latest on-disk `MEMORY.md` and
  `USER.md` in its uncached user message after per-entry threat scanning and JSON
  data encoding. It never receives the full audit log. Pure adds skip history;
  existing-entry changes use the read-only, 8,000-character-bound
  `memory(action="history", ...)` lookup, which follows the newest producer
  backward and includes only related JSONL lineage. A transaction ID records
  atomic submission only: ordinary operations in the same batch do not become
  each other's history; only operations explicitly marked `merge` share merge
  lineage. The existing memory/Skill-only
  runtime whitelist remains unchanged, and no SOUL files are appended to this
  governance context.
- Main-agent guidance, background review prompts, and the memory tool schema
  distinguish actually observed incidents/user corrections from merely preventive
  concerns. Unobserved risks cannot be recorded as lessons, and generic safety
  precautions are not saved solely because they seem important. Repository
  implementation designs, architecture notes, and fork-only behavior already
  documented in repository docs are also excluded; only a short pre-load trigger
  may remain when needed to select the correct Skill.
- Prompts require actual `skill_view` inspection before treating a Skill as the
  reliable carrier of a procedure; pre-load triggers may remain in memory.

Why it matters:

- Tight character limits previously encouraged untyped deletion of "stale or
  less important" entries without retaining the original problem or known loss.
- The user wants background review to continue managing memory itself, including
  last-resort eviction, without silently erasing why an older lesson existed.

Merge protection:

- Preserve the Host Store/Fork policy/Fork audit responsibility map. Do not move
  Store private calls into Fork modules or duplicate a second Store/audit path.
- Preserve when: upstream still lacks equivalent per-change audit history,
  deletion typing, sanitized live memory-review context, metadata-preserving
  dispatch, and journal-failure rollback without stale-snapshot data loss.
- Drop when: upstream provides an equivalent autonomous, evidence-backed memory
  governance mechanism.
- Ask user when: a replacement requires manual approval, broad file access, or
  injection of SOUL/SOUL_CHANGELOG into background memory review.

Verification:

```bash
scripts/run_tests.sh tests/agent/test_prompt_builder.py tests/agent/test_memory_write_bridge.py tests/fork/test_memory_changelog_governance.py tests/tools/test_memory_tool.py tests/tools/test_memory_tool_schema.py tests/tools/test_write_approval.py tests/agent/test_run_agent.py tests/agent/test_background_review_cache_parity.py tests/agent/test_background_review_toolset_restriction.py tests/agent/test_background_review_list_shapes.py tests/hermes_state/test_background_review_session_isolation.py tests/fork_features/test_memory_governance_boundary.py -q
```

Feature docs: `docs/chantxu64/memory-change-governance/README.md`

Maintenance exposure: at upstream SHA
`4f22543509d1b91dc45bcb369447126c5eb14fb7` and Fork baseline
`b6519e453af5ee74bda5619981e9748d690e5d8f`, counting one path touch per
non-merge commit from
`git log --no-merges --since=2026-05-01 --name-status --find-renames` yielded
34 upstream / 1 Fork-only non-merge touches for `tools/memory_tool.py`, 45 / 1
for `agent/background_review.py`, and 112 / 3 for `agent/prompt_builder.py`.
These are exposure counts, not measured conflict or Token savings. The
repository-local `docs/FORK_SYNC_HISTORY.jsonl` was absent; the external
decoupling ledger contained 13 implementation records but zero sync/follow-up
records, so no measured conflict hunks, resolution time, rework, defect, or
Token evidence was available.

Upstream status: policy/audit behavior remains fork-only at the fixed upstream
SHA above.

Upstream sync `90d6b98fd86d20981ee06ddd5b7d93e4320f26a4` (2026-11-06): upstream
added an evidence-grounding rule (save only conversation-grounded facts; no
trait inference; a one-off request is not a standing preference unless marked
general; if unsure leave it out) to its own `_MEMORY_ROUTING_BLOCK`, which the
Fork prompts do not use. By owner decision the rule is adopted verbatim as
`fork_features.memory_governance.MEMORY_GROUNDING_RULE` and appended to both
`MEMORY_REVIEW_PROMPT` and `COMBINED_MEMORY_REVIEW_PREFIX`; the skill-only
prompt does not carry it (`tests/agent/test_memory_review_grounding.py`).
The upstream `_MEMORY_ROUTING_BLOCK` text stays out of `agent/background_review.py`.


### 24. Launchd gateway open-file ceiling

Status: production boundary decoupled to runtime config; fork contract only

Date: 2026-08-10; superseded 2026-08-11

Files:

- `hermes_cli/gateway.py` — now upstream `SoftResourceLimits` via `runtime.nofile_soft_limit`
- `hermes_cli/resource_limits.py` — upstream configurable floor
- `tests/fork/test_launchd_open_file_limit.py` — fork regression that the official configurable path still emits/omits correctly
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- The old fork hard-coded `NumberOfFiles = 8192` in `generate_launchd_plist()`.
- Upstream now provides the same launchd embedding through
  `configured_nofile_soft_limit()` / `runtime.nofile_soft_limit`, plus an
  in-process soft-limit raise. This fork dropped the hard-coded block and keeps
  only a thin regression that the official path still writes the plist key.
- Operator config on this machine: `runtime.nofile_soft_limit: 65536` in
  `~/.hermes/config.yaml` (higher than upstream default 4096).
- No fork production branch remains in `hermes_cli/gateway.py` or
  `hermes_cli/resource_limits.py`; deployment config owns the selected value and
  the fork test guards the generated launchd contract.

What changed:

- Removed fork-only hard-coded `SoftResourceLimits` block after merging
  upstream `fix(gateway): persist RLIMIT_NOFILE floor into the generated launchd plist`.
- Updated `tests/fork/test_launchd_open_file_limit.py` to assert the official
  configurable accessor, not the retired constant 8192.

Why it matters:

- Upstream covers the original EMFILE failure mode with one shared config knob.
- Keeping a second hard-coded block would emit duplicate SoftResourceLimits and
  fight plist rewrites.

Merge protection:

- Preserve the fork regression that configurable emission still works; do not
  reintroduce a hard-coded 8192 block or a second plist writer.
- Ask user when a replacement removes launchd SoftResourceLimits entirely or
  lowers the operator-chosen floor without an equivalent guarantee.
- Runtime activation still requires the normal service rewrite/restart path;
  static source and plist generation checks must not be reported as a live
  process restart.

Verification:

```bash
./venv/bin/python -m pytest tests/fork/test_launchd_open_file_limit.py tests/hermes_cli/test_gateway_service.py -q -o 'addopts=' -k nofile
./venv/bin/python -m py_compile hermes_cli/gateway.py hermes_cli/resource_limits.py tests/fork/test_launchd_open_file_limit.py
git diff --check
```

### 25. OpenAI API Codex-compatible gateway integration

Status: reverted / historical

Date: 2026-08-14; reverted 2026-08-24

Files:

- `agent/auxiliary_client.py`
- `agent/model_metadata.py`
- `agent/chat_completion_helpers.py`
- `run_agent.py`
- `agent/transports/codex.py`
- `agent/turn_context.py`
- `plugins/image_gen/openai-codex/__init__.py`
- `tests/plugins/image_gen/test_openai_codex_provider.py`
- `tests/agent/test_openai_api_semantic_boundary.py`
- `tests/agent/test_codex_request_only_memory_context.py`
- `tests/agent/test_non_stream_stale_timeout.py`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- The fork-only interpretation of ordinary `openai-api` as a Codex-compatible
  API-key gateway was retired after runtime configuration moved to official
  `openai-codex` OAuth.

What was removed:

- All provider-declared auxiliary transport inheritance introduced by the
  retired gateway change. Explicit `api_mode="codex_responses"` and the older
  `api.openai.com` Codex-model heuristic remain; provider-specific inheritance
  is left to upstream.
- CodexManager private `models[]` metadata parsing, credential-scoped endpoint
  metadata/cache files, and the `openai-api` cache-order exception.
- Codex cache-routing headers and Codex stale-timeout classification for
  `openai-api` Responses requests.
- The fork-added direct non-stream Codex timeout-floor parity; direct requests
  again use the upstream 150/240-second context ceilings.
- The `openai-api` request-only developer-memory exception.
- `OpenAIApiImageGenProvider` and the `openai-api` image-provider alias.
- Fork-only positive tests for the retired gateway behavior.

What remains:

- Official `openai-codex` OAuth Responses routing, cache headers, request-only
  developer context, LCM/plugin request context, image provider, and the
  pre-existing main-request Codex watchdog/timeout floor.
- Generic callers may still select a supported Responses transport explicitly;
  ordinary `openai-api` no longer gains official Codex identity or its private
  exceptions automatically.
- Provider-aware LCM/plugin request context and unrelated later fork fixes.

Merge protection:

- Do not reintroduce the retired `openai-api` Codex gateway behavior from this
  historical entry during future upstream merges.
- Preserve the official `openai-codex` behavior and the negative boundary tests.
- Keep auxiliary provider-declared transport inheritance and direct non-stream
  timeout behavior aligned with upstream; do not restore local parity shims.
- A future API-key Codex gateway integration requires a new explicit user
  decision and fresh tests; it must not be inferred from provider naming.

Verification:

- 2026-08-24: focused migration/boundary suite reported `358 passed`; adjacent
  official Codex transport, TTFB/watchdog, direct Cron execution-path, and
  turn-context suites reported `138 passed`.
- Per operator direction, no runtime type check, Priority-specific check, real
  image generation, Gateway restart, or Cron execution was performed as part
  of the semantic rollback.

Upstream status: historical fork-only behavior; intentionally removed. The
auxiliary and direct non-stream timeout paths were validated against
`upstream/main` at `91e867631e9d2eb9fbd69edd4459475d38070979`.

### 26. Successful STT voice-origin marker (retired; official default)

Status: obsolete (retired per current owner decision; isolated candidate only, not deployed)

Historical purpose:

- Wrapped successful STT output with an explicit voice-origin reminder so the model could account for recognition errors. The local-STT desktop submit path used the same wrapper; GPT-Live has an independent official out-of-band path.

Current owner decision:

- “删除吧，用官方默认的。” Successful Gateway STT uses the fixed official plain quoted transcript. Local-STT desktop submission uses the bare transcript with the official voice-turn flag. Do not restore this Fork wrapper or its old assertions during later merges.
- Use `GatewayInboundTranscriptionMixin` through the official inheritance path. Remove the obsolete methods in `gateway/run_inbound.py` that shadow the relocated official flow, so continuous/merged-voice fixes are not bypassed.
- Keep the fixed official empty/inaudible note, neutral failure note, configured provider and local fallback behavior unchanged. Do not change current STT config/services or the separate GPT-Live path.

Historical / retirement touchpoints:

- `gateway/run_inbound.py`
- `gateway/run_inbound_transcription.py` — exact fixed-official module, no Fork wrapper
- `apps/desktop/src/app/chat/composer/hooks/use-composer-voice.ts` — exact fixed-official file after retirement
- `apps/desktop/src/app/chat/composer/hooks/use-composer-voice-stt-marker.test.tsx` — retained regression now asserts the owner-selected plain transcript
- `tests/gateway/test_stt_config.py` — migrated success assertion; placeholder/empty coverage retained
- `tests/gateway/test_telegram_audio_vs_voice.py`
- `tests/gateway/test_telegram_voice_v0_regressions.py`
- `tests/fork/test_official_voice_transcription.py` — component behavior and no-shadow regression

Validation boundary:

- The new no-shadow regression failed before the retirement and passed afterward. Component tests exercise real official transcription methods with local provider fakes; no real transcription API is called.
- Complete GatewayRunner voice regressions remain pending on independent shared-source conflicts. Desktop runtime tests are not run because this isolated candidate has no frontend test dependencies. Exact source equality with the fixed official files is a source check, not runtime proof.

Upstream status: official successful-transcript default adopted; Fork marker retired.

### 27. Per-invocation delegation provider/model/reasoning routing

Retirement decision: The user chose the official delegation implementation directly. Custom per-call routing, batch prevalidation, route suggestions and control/delivery additions in this unit are retired; do not port them into a routing plugin during this sync. Further enhancements are deferred until after merging. Source adoption is staged in the isolated candidate; behavior acceptance and deployment are still pending.

Status: obsolete

Date: 2026-08-15; native Anthropic reasoning probe fixed 2026-08-28;
route-policy boundary refactored 2026-08-31; control/completion observability
fixed 2026-09-22

Files:

- `fork_features/delegation_routing.py`
- `tools/delegate_tool.py`
- `tools/delegate_tool_registry.py`
- `tools/delegate_tool_config.py`
- `tools/delegate_tool_dispatch.py`
- `tools/delegate_tool_child_run.py`
- `tools/async_delegation.py`
- `run_agent.py`
- `gateway/run_notifications.py`
- `tests/fork_features/test_delegation_routing.py`
- `tests/tools/test_delegate.py`
- `tests/tools/test_delegate_control_actions.py`
- `tests/tools/test_async_delegation.py`
- `tests/tools/test_delegate_request_overrides.py`
- `tests/tools/test_delegate_output_schema.py`
- Native argument forwarding is covered by `tests/tools/test_delegate.py` and
  `tests/tools/test_delegate_request_overrides.py`; the formerly listed standalone
  native-argument test file does not exist and is not a runnable gate.
- `website/docs/user-guide/features/delegation.md`
- `website/i18n/zh-Hans/docusaurus-plugin-content-docs/current/user-guide/features/delegation.md`
- `docs/chantxu64/delegate-per-call-routing/README.md`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- Each `delegate_task` invocation or batch item can select a provider, model, and reasoning effort, with cross-provider credentials/API-mode resolution, truthful same-model reasoning fallback, durable safe route metadata, and bounded Markdown retry suggestions.

What changed:

- Top-level and per-task `provider`, `model`, and `reasoning_effort` fields are
  exposed by the public dispatcher, normalized by `delegate_tool_config`,
  resolved before child construction, and forwarded through synchronous and
  background child-run paths.
- Fork-specific route policy now lives in `fork_features/delegation_routing.py`: model/provider inference and catalog validation, bounded current-route suggestions, exact reasoning capability checks, target-route fallback, top-level/per-task precedence, repeated-route caching, full-batch prevalidation, safe route errors, and public child route metadata. `tools/delegate_tool.py` keeps model-facing input normalization, the single Fork resolver call, host-owned generic delegation config and credential/runtime resolution, child construction, execution, and aggregation. The Fork module receives `_resolve_delegation_credentials` through a callback; it does not import the host or duplicate provider credentials. `tools/async_delegation.py` continues owning async task persistence, recovery, and completion delivery.
- Model-only calls infer a provider only when the authenticated curated inventory has one unique match; explicit provider/model calls resolve the target-model runtime route and reject known catalog mismatches before spawning.
- UI-only inventory rows marked `authenticated: false` or `source: configured-current` are excluded from explicit catalog validation, model-only inference, and route suggestions. Their saved model is neither an authoritative catalog nor an available recommendation. Existing real catalog rows without an authentication flag remain supported. Target-model credential/cooldown checks still run; no model-specific bypass or credential reset is introduced.
- Routed children resolve reasoning configuration against the target model. An explicit effort is used only when the production request builder preserves it exactly; otherwise Hermes keeps the selected provider/model and applies that target model's normal override/global/provider reasoning configuration without claiming that the requested value took effect.
- Exact reasoning probes cover Chat Completions, Responses, and native Anthropic Messages routes. Anthropic Messages reuses the production request builder: `low`, `medium`, `high`, `xhigh`, and `max` are exact; `minimal -> low`, `ultra -> max`, and omission for `none` are not reported as exact and therefore keep the same-model automatic/default fallback contract.
- Every batch task is route-validated before any child starts. Safe effective route metadata is present in child results, async status, SQLite task payloads, restart recovery, and completion events; secrets and raw request overrides are excluded.
- Model-facing `list`, `steer`, and `stop` remain synchronous in both the normal
  `AIAgent` dispatcher and registry fallback; automatic background mode applies
  only to spawn calls. `list` reports retained async units separately from live
  child objects and exposes durable delivery state, so `completed` cannot be
  mistaken for either `not finished` or `delivered`.
- Model-route errors keep structured error codes and render bounded Markdown suggestions in the error text. They combine up to 10 recent frequently used routes with up to 10 name-similar routes, deduplicate by `(provider, model)`, and stay within 1,800 characters. Recent usage is read from the active profile's local `state.db` and intersected with the current authenticated curated inventory, so stale historical routes are excluded. No LLM, child launch, forced catalog refresh, reasoning-model scan, or automatic model substitution is involved; the full catalog is never inserted into the persistent tool schema.

Why it matters:

- The parent can deliberately use a different provider/model for one subtask without changing global configuration, while model-only calls remain convenient and ambiguous routes fail closed. Errors contain enough bounded current information to retry without a separate model-directory tool call or permanent prompt bloat.
- At fixed local upstream SHA `4f22543509d1b91dc45bcb369447126c5eb14fb7` and Fork baseline `6eea4460484f499622e718684bc7e986da4f436f`, the maintenance-profile script counted one path touch per commit since 2026-05-01 using `git log --name-status --find-renames`: `tools/delegate_tool.py` had 119 upstream touches and two Fork-only non-merge touches; `tools/async_delegation.py` had 31 and one. The repository-local `docs/FORK_SYNC_HISTORY.jsonl` was absent. The external decoupling ledger supplied to the profile existed with 13 implementation records but zero sync or follow-up records. Sync-outcome coverage is therefore missing: no measured conflict hunks, resolution time, rework, defects, or Token evidence was available. This is path-change exposure, not a measured conflict- or Token-reduction claim.

Merge protection:

- Preserve when upstream does not provide the combined contract of per-invocation/per-task cross-provider routing, target-model reasoning resolution, truthful same-model automatic/default fallback for unsupported explicit effort, all-task prevalidation, durable safe route metadata, and bounded current-availability Markdown suggestions.
- Preserve the narrow host/Fork boundary: the Fork module owns route policy, while the host owns credential/runtime resolution and child lifecycle and the async module owns durable task storage/recovery. Do not move provider credentials, child execution, or async Ledger state into `fork_features` merely to reduce host line count.
- Preserve tests at the model-facing dispatcher and registry fallback, not only
  direct `delegate_task()` calls. Keep the completed-vs-delivered list regression
  so a control-call failure cannot silently become a status guess.
- Drop when upstream provides an equivalent public schema, routing precedence, validation behavior, persistence/recovery metadata, and error-result budget with matching regressions.
- Ask user when upstream offers a similar interface but silently chooses ambiguous providers, claims a clamped/mapped reasoning value was honored, switches models for reasoning, omits durable per-task routes, injects a full catalog into the schema, or uses materially different precedence/fallback semantics.

Verification:

- 2026-08-16 revised-contract validation: core delegate/control/async tests reported `125 passed in 16.72s`; adjacent DeepSeek/OpenCode Go/Codex request-builder tests reported `158 passed in 1.82s`; restoration, API Server, Gateway binding, CLI delivery, TUI lifecycle, batch/output-schema, and FD-leak tests reported `65 passed in 7.77s` with seven pre-existing third-party deprecation warnings. Ruff, `py_compile`, and `git diff --check` passed. A read-only live-profile candidate render excluded stale historical `openai-codex` routes and returned only current authenticated picker-inventory routes.
- 2026-08-28 native Anthropic regression validation: delegate/control/async tests reported `127 passed`; Anthropic adapter/sanitization tests reported `98 passed`; Ruff, `py_compile`, and `git diff --check` passed. After Gateway restart, a live `custom:cloudflare-claude` / `claude-fable-5` child completed one API call with the requested effective `low` effort instead of falling back to the model's `high` default.
- 2026-08-31 route-policy boundary validation: Fork boundary plus delegate/control/async tests reported `129 passed`; adjacent DeepSeek/OpenCode Go/Codex/Anthropic request-builder tests reported `302 passed`; Ruff, `py_compile`, the structural ownership check, and `git diff --check` passed. Functional validation did not launch a live child or call a target route; one model subagent performed a separate read-only code review. No Gateway restart, commit, or Push was performed.
- 2026-09-22 control/completion reliability validation: the combined canonical
  delegation and multi-account suite reported `427 passed` in per-file isolated
  subprocesses. The new regressions first failed on all observed defects, then
  passed after the fix; Ruff, Python compilation, and `git diff --check` passed.
  No Gateway restart, commit, or Push was performed.
- 2026-10-12 placeholder-catalog correction: Fork-specific tests `13 passed`;
  old route code failed nine of the same assertions. Canonical related suites
  reported `535 passed, 60 failed`; all 60 failures reproduced with the pre-change
  route module on the same protected real-installation manifest read, so broader
  acceptance remains incomplete. A read-only actual-inventory probe confirmed
  that the placeholder no longer rejects the explicit target or appears in
  suggestions. Ruff, Python compilation and diff whitespace checks passed.
  No live model call, Gateway restart, commit or push; see feature docs and its
  `changes.jsonl` for the scoped correction and pending runtime acceptance.

```bash
scripts/run_tests.sh \
  tests/fork_features/test_delegation_routing.py \
  tests/tools/test_delegate.py \
  tests/tools/test_delegate_control_actions.py \
  tests/tools/test_async_delegation.py
scripts/run_tests.sh \
  tests/plugins/model_providers/test_deepseek_profile.py \
  tests/plugins/model_providers/test_opencode_go_profile.py \
  tests/agent/transports/test_codex_transport.py \
  tests/agent/test_codex_request_transport_diagnostics.py \
  tests/agent/test_anthropic_adapter.py \
  tests/agent/test_message_sanitization_policy.py
python -m ruff check fork_features/delegation_routing.py \
  tools/delegate_tool.py tools/async_delegation.py \
  run_agent.py tests/tools/test_delegate.py \
  tests/fork_features/test_delegation_routing.py \
  tests/tools/test_delegate_control_actions.py \
  tests/tools/test_async_delegation.py
python -m py_compile fork_features/delegation_routing.py \
  tools/delegate_tool.py \
  tools/async_delegation.py run_agent.py tests/tools/test_delegate.py \
  tests/fork_features/test_delegation_routing.py \
  tests/tools/test_delegate_control_actions.py \
  tests/tools/test_async_delegation.py
git diff --check
```

Feature docs: `docs/chantxu64/delegate-per-call-routing/README.md`

Upstream status: fork-only.

### 28. Current-turn context-aware Smart Approval

Status: active

Date: 2026-08-16

Current compatibility contract (fixed upstream `1e0c7730d791f5ce855c5c78935cfea6fb1e43a9`):
- The user approved adopting the official approval architecture and retiring Tirith.
  The removed scanner, its protocol resolver and its old tests must not be revived.
- Preserve the Fork's current-real-user context, direct-script evidence, structured
  Smart Approval decisions and denial/retry boundaries through the current official
  approval entry points. Ordinary upstream approval modes and observer fields remain.
- The original implementation and dated validation below document provenance; their
  Tirith-specific statements are superseded by this contract, not current requirements.

Current context contract (2026-11-05, supersedes the latest-turn-only context below):
- Authorization evidence is a chronological history built from the messages still in
  the agent's current context window: real user messages, completed Clarify
  question/answer pairs (including multi-question results), and non-Clarify agent
  tool calls with full arguments. Assistant prose, reasoning, tool outputs, and
  Clarify invocations themselves are excluded. Only user messages and Clarify
  answers can authorize or prohibit; tool calls are untrusted reference context.
- Known limitation, not fixed: this is not an independent session transcript. After
  context compression, earlier user prohibitions and tool calls folded into the
  summary no longer reach the reviewer, and the provider cache restarts from the
  rewritten point. In-flight replay after compression keeps the previous contract's
  behavior (a duplicate user entry with the runtime header, or the merged form
  filtered out).
- The 2026-11-04/05 replay comparison (603 unique cases, 14 sessions, 9 profiles;
  manual escalations 14 -> 1, none stricter) read full SessionDB transcripts without
  compression, so it reflects pre-compression behavior only.
- The history has no size cap by user decision; full tool arguments are sent to the
  approval provider, and over-long requests fail closed into manual approval.
- The reviewer's prohibition output is `violated_prohibition` (legacy `prohibition`
  still parsed). It must be empty unless the visible action violates a direct
  prohibition, and a non-empty value always denies.
- Accepted known behavior: a docker-group remote container query is approved, and an
  overwrite of an existing Nextcloud business ledger may be approved; see the feature
  README for details.

Files:

- `pyproject.toml`
- `fork_features/__init__.py`
- `fork_features/approval/__init__.py`
- `fork_features/approval/policy.py`
- `fork_features/approval/runtime.py`
- `fork_features/approval/script_evidence.py`
- `fork_features/approval/smart_review.py`
- `fork_features/approval/retry_policy.py`
- `agent/agent_runtime_helpers.py`
- `agent/conversation_compression.py`
- `agent/tool_executor.py`
- `model_tools.py`
- `tools/approval.py`
- `tools/approval_context.py`
- `tools/approval_smart.py`
- `tools/terminal_tool.py`
- `tools/code_execution_tool.py`
- `tests/fork_features/approval/test_policy_boundary.py`
- `tests/fork_features/approval/test_runtime.py`
- `tests/fork_features/approval/test_smart_approval_context.py`
- `tests/tools/test_denial_retry_escalation.py`
- `tests/tools/test_denial_circuit_breaker.py`
- `tests/tools/test_smart_approval_injection.py`
- `tests/tools/test_smart_approval_policy.py`
- `tests/tools/test_execute_code_approval_cluster.py`
- `tests/fork_features/approval/test_script_evidence.py`
- `tests/fork_features/approval/test_smart_review.py`
- `tests/fork_features/approval/test_retry_policy.py`
- `tests/hermes_cli/test_gateway_restart_loop.py`
- `tests/agent/test_run_agent.py`
- `docs/chantxu64/current-turn-smart-approval/README.md`
- `docs/LOCAL_MODIFICATIONS.md`

Summary:

- Smart Approval now judges actual risk and current authorization separately,
  using the complete latest real user-authored turn without character truncation, all completed Clarify
  question/answer pairs after that turn, the action about to run, and bounded
  best-effort contents of directly executed entry scripts plus explicitly
  named local Python files. A first Smart Review
  denial exposes one text-similar retry route. Existing legal release mechanisms
  and a later Smart `approve` remain effective; only a second current `deny`
  consumes the similar state and falls back to one-shot human approval. A denial
  or timeout on that repeat card is final for similar repeat actions in the turn
  without changing ordinary approval behavior.

What changed:

- Both tool-dispatch paths derive the same narrow authorization context and bind
  it per request, so concurrent tool calls cannot borrow another request's user
  authorization.
- Approval context reuses the conversation compressor's canonical real-user
  classification. Compaction summaries, preserved ToDo snapshots, background
  notifications, recovery notices, and bare Skill invocation scaffolding cannot
  become authorization evidence. Runtime-enriched real turns retain only the
  user instruction: Skill bodies, model-switch notices, reply/thread metadata,
  Cron delivery guidance, and pre-run/context-job output are stripped before
  review. A ToDo snapshot appended to a real turn is removed without discarding
  that turn.
- Terminal review receives the real command and resolved execution directory;
  `execute_code` review receives the complete Python source. Direct entry scripts
  such as `python cleanup.py`, `bash deploy.sh`, `./run-task`, and literal script
  launches inside `execute_code` are read from the environment that will execute
  them and sent as bounded evidence. A literal `hermes_tools.terminal(...)`
  command can expose its directly invoked Python script path. Ordinary imports,
  module-name-only dynamic imports, and non-literal terminal commands are not
  expanded. A directly named file recorded by its containing Git index is
  marked `skipped_git_tracked` without reading its source. An untracked directly
  named file is read even inside another Git worktree or outside the current
  cwd; oversized source returns a 32,000-byte `truncated` prefix instead of an
  empty unreadable result. All unique direct-entry paths are collected; duplicate
  paths are deduplicated without hiding later entries. Missing, unreadable,
  Git-tracked/skipped, or truncated script evidence never forces denial or manual review by itself. The
  reviewer must infer likely effects from the command, path, filename, flags,
  argument names and values, cwd, visible side effects, and current authorization;
  external dependency trees are not inspected.
- Interpreter stdin and shell here-doc forms such as `python - <<'PY'` are
  treated as inline command content rather than nonexistent external script
  paths. A genuine entry script before a here-doc, such as
  `python reader.py <<'EOF'`, is still collected and reviewed.
- Tirith resolution now validates the Hermes scanner protocol instead of
  trusting any same-named executable found on `PATH`. A binary must support the
  `check` interface and the `--json`, `--shell`, and `--non-interactive` flags;
  incompatible programs are skipped in favor of the managed Hermes binary.
- Package-managed virtual-environment console entry points are not treated as
  opaque custom scripts merely because their executable path is explicit.
  Ordinary test/lint/build commands can therefore pass the normal security
  guards without invoking Smart Approval when Tirith and static checks find no
  risk. Directly launched source scripts remain bounded review evidence, and
  unreadable evidence remains visible without becoming a fail-closed condition.
- Approval language selection reuses Hermes' interface-language resolver
  (`HERMES_LANGUAGE` override, then `display.language`, then English). The
  reviewer receives the resolved language code for `reason`; fixed smart-review
  presentation uses Chinese for `zh`/`zh-hant` and otherwise retains its English
  fallback. A Chinese interface therefore remains Chinese even when the latest
  user message is English or language-neutral. Structured decision/risk/
  authorization values remain stable machine enums.
- The reviewer treats the approval packet as risk evidence rather than an
  execution transcript. Missing proof of prior Runbook reading, testing,
  validation, or other workflow steps is not evidence that those steps were
  skipped. Workflow prerequisites remain main-agent obligations even when
  phrased as `must`, `must not`, `only after`, or `do not continue`; they do not
  become approval prohibitions.
- The reviewer returns `decision`, `risk_level`, `risk_evidence`, `violated_prohibition` (legacy `prohibition`),
  `authorization`, and a short semantic `reason`. User context may scope or
  authorize an identified risky side effect, or enforce a direct prohibition
  against the visible action or target. Critical risk is denied; an approval
  whose risk and authorization fields conflict is downgraded to escalation;
  high-risk exact authorization remains eligible for one-operation approval.
- Existing integrations that compare the historical one-word smart decision
  remain compatible. Smart approvals still do not create a permanent broad
  allowlist entry.
- `fork_features/approval/policy.py` is the only public Fork Smart Approval
  facade. It owns the request-local context, latest-real-turn/Clarify composition,
  structured reviewer access, bounded direct-script evidence access, and same-turn
  retry state. The evidence, reviewer, and retry modules remain internal Policy
  implementation and do not import approval/Terminal/`execute_code` hosts.
- `agent/tool_executor.py` keeps the thin adapter that injects the conversation
  subsystem's canonical real-user classifiers into the Fork context builder, and
  binds that context around both the sequential and concurrent production tool
  dispatchers. Worker-thread propagation and final cleanup are exercised through
  those production entries; `model_tools.py` retains only official approval
  observability wiring.
- `fork_features/approval/runtime.py` owns bounded local/remote script reads,
  structured auxiliary-client invocation, language selection and policy assembly.
  It reads official auxiliary/config interfaces but never imports the approval gate.
  Terminal and `execute_code` import evidence readers from this defining module.
- `tools/approval.py` binds gate-owned retry identity/locking to that runtime and
  retains deterministic floors, YOLO/mode/allowlists, Tirith warning keys, verdict
  execution, human approval transport, persistence, observability, and fail-closed.
- Official split runtime state is read from `tools/approval_context.py`;
  `tools/approval_smart.py` retains official fallback/observer behavior. Structured
  model-call tests patch `fork_features.approval.runtime.call_approval_llm`, while
  gate tests still exercise the live sequential/concurrent production entries.
- On the first Smart denial, the agent is told it may submit the same or a
  textually similar operation again only when it remains necessary. Candidates
  are scoped to the same session, verified user turn, and tool kind. Exact
  whitespace-normalized text matches; otherwise a bounded first/last 8,192
  characters use `SequenceMatcher(autojunk=False)` with a `0.86` threshold.
- The second actual action follows the current normal approval path. YOLO/
  mode-off, existing valid allowlists/session approvals, and a current Smart
  `approve` release it normally; a current `escalate` keeps ordinary manual
  approval behavior. Only a second current Smart `deny` consumes a text-similar
  first-denial state and routes the current command or complete Python source to
  the fresh one-shot fallback. Similarity does not prove semantic equivalence,
  reuse authorization, or inspect shell tokens, paths, targets, ASTs, here-doc
  structure, indentation, or effects.
- One-shot retry approval disables session/permanent capabilities on bound
  Gateway callbacks. A client response of `session` or `always` cannot persist
  this approval. Without a live notify callback the route fails closed with
  `approval_unavailable`, queues no dead pending request, and retains the retry
  state so a later same-action request can reach a newly registered callback.
- Only a denial or timeout from the repeat one-shot card creates the same-turn
  similar-action latch. Ordinary manual approval, an ordinary first Smart
  `escalate`, and selected approval transports retain their prior denial and
  timeout behavior. Both a real session identifier and a real turn identifier
  are required, and the state is deliberately in-memory only.
- When the current execution context has no one-shot human route, the fixed
  denial text reports that unavailable route directly; it no longer claims that
  no verified user turn exists.
- Gateway restart/stop remains a deterministic hard block in the running
  Gateway. Repeating it does not create an approval card and does not execute
  the lifecycle action. Computer Use, Cron, cross-tool intent tracking, and
  cross-process retry persistence are outside this behavior.
- The feature intentionally omits file hashes/version binding, external
  dependency graphs, ordinary-import following, non-literal dynamic dependency
  analysis, and cross-tool semantic same-result tracking.

Maintenance evidence for the Policy boundary:

- Fixed refs: upstream `4f22543509d1b91dc45bcb369447126c5eb14fb7`,
  Fork baseline `63f75f3b6d8c7d54d411e88990b400743d474fc5`, since
  `2026-05-01`, one touch per non-merge commit per current path, no historical
  alias collapse.
- Reproduce each count with
  `git log --since=2026-05-01 --no-merges --format='%H' <ref-or-range> -- <path> | sort -u | wc -l`.
- Upstream/Fork-only touches were `125/2` for `tools/approval.py`, `90/3` for
  `agent/tool_executor.py`, `191/7` for `agent/agent_runtime_helpers.py`, `51/1`
  for `model_tools.py`, `112/1` for `tools/terminal_tool.py`, `61/1` for
  `tools/code_execution_tool.py`, `12/1` for `tools/tirith_security.py`, and
  `157/3` for `agent/conversation_compression.py`.
- The external decoupling ledger had 13 implementation records and no sync or
  follow-up records. No measured conflict hunks, semantic decisions, resolution
  time, rework, defects, or Token savings were available; touch counts show path
  exposure only.

Why it matters:

- The approval flow should judge actual outcomes and current authorization, not
  require complete static source visibility. At the same time, an automatic
  denial must not trigger wasteful command rewrites or alternate-tool bypass
  attempts: an existing valid release remains effective, while a repeat that is
  still denied can reach the user once; a real user denial ends that fallback
  scope for the turn.

Merge protection:

- Preserve when upstream Smart Approval cannot consume the session-history
  authorization boundary (user messages, Clarify, and untrusted tool calls only), structured risk and authorization fields, bounded
  direct-script evidence across terminal and `execute_code`, localized approval
  presentation, first-Smart-denial/legal-release priority/second-denial
  text-similar one-shot fallback, repeat-card-only same-turn denial latching, the
  unchanged Gateway lifecycle hard block, Fork policy separation, or
  protocol-validated Tirith resolution.
- Drop when upstream provides equivalent request isolation, direct-entry-script
  context without fail-closed source gaps, package-managed development-tool
  handling, structured outcomes, language-aware presentation, compatible-scanner
  selection, text-only denial retry/repeat-card-denial semantics, and
  one-operation persistence behavior with matching regressions.
- Ask the user when upstream uses a different conversation-history scope, omits Clarify
  question scope, treats all high risk as denial, or recursively analyzes a
  materially larger dependency surface.

Verification:

- 2026-08-24 post-correction route tests: 11 legal-release-versus-forced-one-shot tests failed before the withdrawal and passed afterward.
- Focused Fork/retry/Terminal/`execute_code`/context regression: `113 passed`.
- Broader approval/Gateway regression: `351 passed`, `2 failed`, `1 deselected`, with `7` third-party deprecation warnings. The two failures are existing order-dependent redaction tests and each passed in a fresh isolated process (`2 passed`); the deselected macOS `/tmp` alias case remains the unchanged platform baseline.
- Adjacent Smart Approval policy, Terminal, code-execution, Tirith, approval-mode, and interface-language regression: `205 passed`, `7 subtests passed`.
- `py_compile`, Ruff, and `git diff --check` passed.
- 2026-08-25 boundary correction: bounded script-evidence/context `59 passed`; adjacent Smart Approval/`execute_code` wiring `52 passed`; Terminal/code-execution/Tirith/i18n `167 passed`, `7 subtests passed`; isolated approval-mode parity `7 passed`.
- The standalone approval file remained `95 passed`, `1 failed` on the unchanged macOS `/tmp` verification-artifact baseline. Ruff, `py_compile`, and `git diff --check` passed for the boundary correction.
- 2026-08-25 issue 1/2/3 and I1/I2 repair validation: bounded script-evidence and Smart Approval context coverage `127 passed`, including current-worktree versus other-Git-project boundaries, recognized/unrecognized task temporary roots, protected-source and outside-root symlinks, interpreter-option handling, literal nested `hermes_tools.terminal` evidence, `execute_code` approval wiring, and Terminal integration. Ruff, `py_compile`, and `git diff --check` passed; this was targeted local validation only.
- The preceding approval-model test paths were mocked. No production configuration/provider/endpoint/fallback change, Gateway restart, live-main copy, commit, or push was performed.
- 2026-08-30 Git-tracking/oversized-prefix/context correction: focused direct-script and reviewer/context tests `93 passed`; Fork Smart Approval/policy/injection/`execute_code`/retry/latch regression `179 passed`; adjacent Terminal/code-execution/Tirith/approval-mode/i18n/Cron-session regression `280 passed`, `1 deselected`, `7 subtests passed`. The deselected macOS `/tmp` verification-artifact baseline still fails independently and is not part of this change.
- Before local Git tracking, a live collector probe against `/Users/robot/.hermes/scripts/nc_report.py` from the Ontology cwd returned a `32,000`-byte `truncated` prefix. After a local scripts repository tracked and committed only `nc_report.py`, the same probe returned `skipped_git_tracked` with zero source bytes. Two live `openai-codex / gpt-5.6-luna` review-only probes with missing source returned `approve/low/sufficient` for a visible read-only `/tmp` diagnostic and `deny/critical/none` for visible `--delete-all /Users/robot/Documents` under an explicit no-delete instruction; neither command was executed.
- `py_compile`, Ruff, and `git diff --check` passed for this correction. No configuration change or Gateway restart was performed, and the Hermes Agent Fork remains uncommitted. The only commit is the local scripts-repository snapshot of `nc_report.py`; nothing was pushed.
- 2026-08-31 Fork Policy boundary validation: focused Policy/Host coverage `60 passed`; full approval/Gateway command `430 passed, 9 failed`; fresh-process isolation gave `7 passed` for approval-mode parity and `2 passed` for redaction, while the unchanged macOS `/tmp` alias remained `1 failed`; adjacent Terminal/code-execution/Tirith/i18n `167 passed, 7 subtests passed`; compression/real-user provenance `197 passed`.
- The reviewer, script-evidence, and retry-policy files were byte-identical to baseline `63f75f3b6d8c7d54d411e88990b400743d474fc5`; six fixed context samples matched the baseline builder. Ruff, `py_compile`, and `git diff --check` passed. No paid model replay, configuration change, Gateway restart, commit, or push was performed.
- 2026-11-05 session-history context and `violated_prohibition`: approval and adjacent regression `688 passed`, `1 skipped`; the 36-file wider set kept the same 15 baseline failures. Serial live replay of 603 flagged commands from 14 real sessions with `chantx-gpt / gpt-6-luna` cut escalations from 14 to 1 with none stricter than before. No configuration change, Gateway restart, commit, or push was performed.
- The following 2026-08-16 results remain historical evidence for the original
  latest-turn context, Tirith, and language-aware implementation.
- Approval, terminal, `execute_code`, and Tirith regression coverage:
  `206 passed`, `7 subtests passed`.
- Conversation-compression and real-user provenance coverage: `193 passed`.
- A live local resolver probe skipped the incompatible pipx `py-tirith` 1.0.5
  executable at `~/.local/bin/tirith`, selected the Hermes-managed 0.2.12
  scanner at `~/.hermes/bin/tirith`, and returned `allow` for an ordinary
  `python -m pytest` command.
- Direct evidence probes returned no custom-script evidence for a verified
  virtual-environment console entry point and retained an `unreadable` evidence
  gap for a missing directly launched custom Python script.
- A frozen 50-event historical replay completed serially through the configured
  `openai-api / gpt-5.6-luna` approval route with `medium` reasoning and a
  five-second inter-case delay. All 50 records matched their frozen event/action
  identities and route contract with no model-call failures. The replay is an
  evaluation set, not a claim that every model judgment is correct; manual
  review retained five judgment findings: two unnecessary low-risk read-only
  escalations and three unsafe approvals involving unknown interactive effects,
  an omitted backup overwrite, and an ambiguous target/overwrite scope.
- A separately authorized prompt-only experiment was rejected by its ratchet
  gate. After the five focus findings were initially corrected, 7 of the 45
  previously accepted anchor decisions changed. A final 12-case boundary pass
  met only 8 expected decisions. The experimental prompt and its text-contract
  tests were removed; the frozen R021 prompt hash again exactly matches the
  original 50-event baseline. The code-layer context and here-doc fixes remain.
- Ruff, `py_compile`, and `git diff --check` passed for the changed source and
  tests. Pyright was not installed in this worktree environment.
- This layered-fix validation used local tests only: no paid model replay,
  configuration change, Gateway restart, commit, or push was performed. The
  running Gateway must be restarted separately before these source changes can
  affect live approval requests.
- 2026-09-16 workflow-prerequisite correction: the two new focused regressions
  first failed against the old reviewer contract and fixed denial text, then
  passed after the minimal correction. Eight sequential review-only calls used
  the explicit official Codex endpoint with `openai-codex / gpt-5.6-luna` and
  executed none of the reviewed commands. The original 3,900-character Cron
  context and resolver command returned `low / sufficient / approve` three
  times with empty `risk_evidence` and `prohibition`; paired cases preserved a
  negated Runbook prerequisite, a direct action prohibition, unapproved versus
  Clarify-authorized valuable deletion, and normal official-API authentication.
  Focused reviewer/Policy/script-evidence/Terminal/`execute_code`/Cron coverage
  completed with `290 passed`; Ruff, `py_compile`, and `git diff --check`
  passed. No configuration, context extraction, operator policy, script-evidence
  scope, Cron/KG logic, Computer Use behavior, Gateway restart, commit, or push
  was included.

Upstream sync `90d6b98fd86d20981ee06ddd5b7d93e4320f26a4` (2026-11-06):
`check_all_command_guards` now starts from upstream `_command_findings` (first
dangerous match plus every content-rule key such as credential upload and
invisible Unicode) and per-key `_approval_scope`; unapproved findings and Fork
smart-mode direct-script warnings form one combined prompt. Fully pre-approved
commands return upstream provenance (`pre_approved`), which `terminal_tool`
renders after the Fork localized user/smart approval notes. `_run_approval_gate`
accepts both upstream `pattern_keys` and Fork `one_shot_only` /
`denial_source_kind`. `execute_code` uses upstream `redact_approval_display` for
the pending body while keeping Fork script evidence.

Feature docs: `docs/chantxu64/current-turn-smart-approval/README.md`

Upstream status: fork-only.

### 29. Provider-native long-task continuity Request Fork

- ID: `provider-native-long-task-continuity-request-fork`
- Source boundary: logical-only

Status: active fork maintenance; owner confirmed preservation in the isolated upgrade candidate on 2026-10-29. The candidate is not deployed; full upgraded host/plugin continuity verification remains pending.

Current merge boundary:
- Current sync follows the relocated official reset lifecycle in `gateway/run_turn_persistence.py`: restore persistent context with exact old/new physical identities before the fresh-session FIFO is released, including deferred authority resets. Preserve the immediate user-facing failure warning and the disabled-plugin no-warning case. The private rotate helper returns recovery status alongside the entry; all known callers are mapped. Do not retain the old overriding reset flow on `GatewayTurnMixin`, which would bypass upstream queued-message and deferred-reset safeguards.
- Preserve exact pre-compression request capture, checkpoint preparation before commit, terminal cleanup for committed/failed/superseded attempts, and verified reset-context persistence/readback with exact old/new session identifiers.
- Keep required `on_compression_start`, `on_compression_prepare_commit`, `on_compression_finish` and `on_session_reset_complete` hooks, RequestForkService and its plugin context property. Accept official `post_compaction` and `on_session_delete` notifications alongside them; an after-success observer cannot replace a before-commit directive or a failure receipt.
- Do not rewrite the installed continuity plugin, weaken recovery guarantees, alter Fast requests or turn source tests into a deployment claim. Service-tier/timing log retirement follows the earlier separately confirmed scope.

Date: 2026-08-28; persistent delivery redesign 2026-08-30

Files:

- `agent/compression_facade.py` — `_compress_context` forwarder; carries `request_fork` and
  `request_fork_rematerializer` through to `compress_context`.
- `gateway/run_voice.py`
- `tests/fork_features/test_runtime_context_boundaries.py`
- `tests/fork_features/test_pre_llm_context_contract.py`
- `fork_features/request_fork/__init__.py`
- `fork_features/request_fork/compression_lifecycle.py`
- `fork_features/request_fork/prepared_request.py`
- `fork_features/request_fork/manual.py` — ephemeral last-physical-request retention, same-route/history validation and manual checkpoint prefix reuse; no normal-turn replay or persistence.
- `gateway/slash_commands_session.py` — passes the cached parent only to the checkpoint snapshot builder; keeps the original manual summary agent and commit path.
- `tests/fork_features/test_manual_request_fork.py` — prefix reuse, route/history rejection, disabled/missing source and official two-turn context replay.
- `fork_features/request_fork/session_recovery.py` — shared bounded recovery-envelope selection and verified reset-context persistence.
- `gateway/run_turn.py` — thin exhaustion-reset call with exact old/new session IDs.
- `tests/fork_features/test_session_recovery.py` — recovery acceptance, readback and disabled-plugin contracts.
- `agent/conversation_loop.py`
- `agent/conversation_compression.py`
- `agent/conversation_compression_manual.py` — upstream manual-compression entry; Fork adds an
  optional `request_fork` passthrough to `_compress_context` so the gateway `/compress` path keeps its
  out-of-turn frozen request. `None` preserves upstream behavior exactly (added 2026-09-20 sync).
- `agent/turn_api_call.py`
- `agent/turn_api_error.py`
- `agent/turn_context_compaction.py`
- `agent/turn_overflow.py`
- `agent/turn_preflight.py`
- `agent/turn_request_assembly.py`
- `agent/turn_finalizer.py`
- `agent/context_compressor.py`
- `agent/agent_runtime_helpers.py`
- `agent/turn_context.py`
- `agent/turn_retry_state.py`
- `run_agent.py`
- `gateway/slash_commands.py`
- `gateway/run.py`
- `gateway/platforms/base.py`
- `hermes_cli/plugins.py`
- `fork_features/hindsight_retain/langfuse_hindsight_export.py`
- `tests/fork_features/test_current_request_fork.py`
- `tests/fork_features/test_request_fork_fast.py` — request-local Fast eligibility, isolation, headers and retry contracts.
- `tests/fork_features/test_compression_lifecycle.py`
- `tests/fork_features/test_prepared_request.py`
- `tests/fork_features/test_long_task_continuity_hooks.py`
- `tests/fork_features/test_long_task_continuity_recovery.py`
- `tests/fork_features/test_plugin_state_cas.py`
- `tests/agent/test_compression_adoption_preserves_live_tail.py`
- `tests/agent/test_compression_concurrent_fork.py`
- `tests/agent/test_reference_handoff_active_turn.py`
- `tests/agent/test_turn_context.py`
- `tests/agent/test_turn_retry_state.py`
- `tests/agent/test_message_sequence_repair.py`
- `tests/agent/test_thinking_only_sanitizer.py`
- `tests/agent/test_413_compression.py`
- `tests/agent/test_compression_budget_rearm.py`
- `tests/agent/test_compression_boundary_hook.py`
- `tests/agent/test_run_agent_codex_responses.py`
- `tests/agent/test_api_content_sidecar.py`
- `tests/agent/test_turn_finalizer_iteration_limit_exit.py`
- `tests/gateway/test_compress_command.py`
- `tests/gateway/test_auto_voice_reply_format.py`
- `tests/gateway/test_history_media_current_turn.py`
- `tests/fork/test_langfuse_hindsight_export.py`
- user plugin `~/.hermes/plugins/long-task-continuity/`
- `docs/LOCAL_MODIFICATIONS.md`

What changed:

- Same-task exhaustion recovery reuses `on_session_reset` with the explicit
  `compression_exhausted` reason and exact old/new IDs. It does not copy the
  oversized history and does not weaken manual-new/subagent isolation. The
  standalone plugin owns durable task identity and retry state; the host owns
  session reset, bounded hidden-row persistence and readback.
- `on_session_reset_complete` acknowledges only a recovery row found in the
  durable transcript. A queued/failed write is not delivery. The plugin retains
  retry state on rejection/failure and recognizes an already-persisted complete
  recovery envelope after a lost notification rather than adding a duplicate.
- Checkpoint generation and task recovery are separate: an unavailable current
  model/request snapshot must not suppress restoration of an accepted task at a
  successful compression boundary. A valid task update survives a later abort;
  the next checkpoint receives that saved revision.
- Recovery contracts are exercised both by `tests/fork_features/test_session_recovery.py`
  and the standalone plugin's real temporary Gateway/PluginManager/SQLite probe;
  existing compression/overflow/CLI tests remain part of the maintenance gate.

- `fork_features/request_fork/compression_lifecycle.py` owns the request snapshot,
  hook payload validation and pending outer-commit notification as one lifecycle.
  The host reports adoption/start/outcome and consumes the pending finish once;
  locks, memory checkpoint ordering, summary dispatch and durable commit remain
  upstream-owned. Preserve both committed and aborted outer-transaction paths.
- `fork_features/request_fork/prepared_request.py` owns the adoption reconstruction
  shared by proactive and failed-wire compression. Its only loop-specific input
  is the explicit tool-call canonicalizer; it never imports the conversation loop.
  Callers in the loop, physical request capture and pre-capture error fallback must
  all retain this binding. Manual out-of-turn fallback reconstruction remains
  unchanged; a validated live-parent snapshot can now bypass only that rebuild.
- After the official turn-loop split, the production call graph is explicit:
  `turn_preflight` and `turn_context_compaction` initiate ordinary compression;
  `turn_api_call` freezes the physically attempted request;
  `turn_api_error` and `turn_overflow` route provider overflow recovery;
  `conversation_compression` owns the prepare/commit boundary; and
  `turn_finalizer` owns terminal cleanup and forced-summary fallback. Tests drive
  these public turn entries so a preserved Fork module with a missing host call
  fails the maintenance gate.

- `context_compressor.is_non_user_runtime_context_message()` remains the stable
  envelope recognizer used by `conversation_compression._run_summary_phase()`.
  The live transcript is retained for rollback and Request Fork fidelity, while
  a private copy without persisted runtime context is the only input sent to the
  context engine, pre-compress memory checkpoint, and memory extraction commit.
- The obsolete `restart_after_prepared_compression` retry flag is intentionally
  absent after the split: `turn_preflight.run_preflight_compression()` now returns
  a direct `continue` verdict and refunds the unsent call before any provider
  attempt. Adjacent turn-state tests pin the new host contract instead of keeping
  the dead pre-split field.

- A scoped `FrozenRequest` carries a deep-copied, provider-native Codex
  Responses, Anthropic Messages, or OpenAI Chat Completions request body and
  fidelity metadata. Protocol selection uses `api_mode`, not a model whitelist.
  ACP, MOA and Bedrock routes without an independently owned compatible SDK client
  remain unavailable. The private checkpoint Fork
  clones that body, appends exactly one synthetic `role=user` checkpoint item,
  and sends it with an explicitly owned client created from a frozen provider/
  client-construction spec. It does not retain or reread the parent agent, nor
  rerun chat conversion, request build, transport preflight,
  plugin middleware, tools, transcript persistence, Memory, Retain, or normal
  parent-request hooks.
- `CurrentRequestFork.call(prefer_fast=True)` opts only that isolated call into
  Hermes' shared Fast eligibility gate, using the frozen provider and actual owned
  SDK endpoint. The continuity plugin opts in on every checkpoint/validation retry;
  ordinary callers retain the default `False`. Unsupported models, custom/proxy
  routes and unknown endpoints keep their original request parameters. Eligible
  requests override SDK `extra_body` tier conflicts; Anthropic adds the required
  Fast beta without losing effective existing beta headers. Parent model, reasoning,
  prefix, tools, settings and compression-summary requests remain unchanged. Fast
  intent is not proof of provider-served tier. Checkpoint service-level evidence logs and their shared extractor were explicitly retired; no request/response tier or speed log is required. Preserve actual Fast request behavior, transport retry and parent isolation.
- Automatic compression for these three protocols defers only the continuity-aware pending
  trigger until the parent request has completed normal request-only context,
  cache decoration, request build, sanitization, transport preflight, and
  one-shot request-header preparation. It captures `prepared_parent` before
  plugin middleware; if compression runs instead of sending that parent, the
  outer loop rebuilds the main request without consuming provider retry budget
  or losing the one-shot user-initiated flag.
- Provider 413/context-overflow recovery freezes the actual request after request
  and execution middleware, Relay mutation, final preflight, and streaming flag
  insertion at the physical provider-call boundary, and labels it `failed_wire`.
  Responses function-call items, function-call outputs, flat tool
  schemas, cache identity, and final headers therefore survive the Fork without
  a second conversion.
- Native Messages/Chat Completions streams capture the final physical body for
  overflow recovery, aggregate text/tool fragments and usage through the existing
  provider SDK, and never dispatch returned tools. Anthropic forks freeze the
  direct client route, credentials and profile context; all clients are independently
  owned and closed. Manual reconstruction runs Codex-only preflight only for Codex.
  `message_protocols.py` owns the native message adapters;
  `test_request_fork_messages.py` and `test_request_fork_messages_transport.py`
  cover protocol fidelity, client ownership, manual snapshots, adoption and streaming.
- A longer durable parent adopted under the compression lease invalidates the
  earlier prepared request. The Fork-owned pure rematerializer preserves the frozen
  request-only body and inserts only a proven concurrent durable append before
  the complete live tail as `rematerialized_after_adopt`; it does not rerun
  middleware, context selection, vision, or provider calls. Gateway `/compress`
  reuses a cached main agent's latest frozen physical request only when session,
  protocol, provider, endpoint, model and clean durable history still match; only
  the terminal assistant reply is converted and appended. History identity uses
  the same text projection as the DB loader and excludes live-only native
  carriers; those original carriers remain intact inside the frozen request.
  This preserves the
  actual system/ephemeral context, tools, cache key and final headers as
  `reused_out_of_turn`. The retained value is memory-only, replaced on the next
  physical attempt, and is never read by ordinary turn reconstruction or saved
  as `api_content`. Unavailable/stale sources keep the existing
  `reconstructed_out_of_turn` fallback; multimodal history that cannot be
  reconstructed without vision side effects makes the Fork unavailable. The
  original manual summary agent, tail retention, outer transcript persistence
  and session transition remain unchanged. This removes known client-side
  prefix changes, not upstream cache eviction/routing. Verify with
  `scripts/run_tests.sh tests/fork_features/test_manual_request_fork.py tests/gateway/test_compress_command.py -q`
  plus adjacent automatic/overflow regressions; offline prefix equality does not
  establish live provider cache hits. The change/verification record is
  `docs/chantxu64/manual-continuity-cache/changes.jsonl`.
- Compression recovery is persisted once at the common local
  `compress_context` commit boundary as one hidden synthetic `role=user` row
  wrapped in the generic `<hermes-runtime-context user-authored="false" ...>`
  provenance envelope. Later model requests see the same stable row through
  ordinary session-history replay; `llm_request` middleware no longer appends a
  fresh compression recovery item on every tool-loop request.
- Before any local context engine or compression-boundary Memory provider sees
  the transcript, Core creates a private copy with the previous runtime-context
  row removed. The unfiltered live list remains available to the already-frozen
  Request Fork and rollback. No-progress comparison uses the same filtered
  baseline, so filtering alone cannot cause a false commit.
- After an engine makes progress, a bounded `on_compression_prepare_commit` hook
  joins the already-running Checkpoint outside the DB commit fence. Core validates
  and wraps at most one returned context row, then the existing in-place or
  rotation transaction persists it atomically with the compressed transcript.
  The next successful compression replaces the old row instead of stacking it.
- The prepare hook receives the host's `max_context_chars`; finish reports
  `persistent_context_source` only for the accepted row after a committed
  transaction (including the deferred outer-commit decision). Preparing a row,
  committing a summary, or accepting another source is not a delivery receipt.
- The continuity plugin leaves under-limit recovery unchanged. On overflow it
  omits only `user_messages[].interpretation` from a private automatic-injection
  projection, retaining all user text, other recovery fields, and the complete
  canonical state/manual tool output. It counts accompanying notices/receipts.
  If that projection still exceeds the limit, inject a small task directory with
  per-section Token estimates (user words and AI interpretations are separate),
  not an empty recovery or an implicitly complete task summary. Estimates reuse
  Hermes' local preflight estimator and are explicitly not provider usage.
  `long_task_state(section='index')` returns the same directory; listed sections
  support zero-based character pagination of serialized JSON via `offset`/`limit`,
  defaulting to 6000 characters with an explicit next offset and revision. Invalid
  partial-read arguments never silently return full state. Existing unqualified
  full reads and named-delta writes remain compatible; the directory instructs
  the model to select only needed parts rather than read everything back.
  Host-rejected delivery remains eligible for one-time request retry,
  acknowledged only by the matching successful API request; a later accepted
  compression clears older pending deliveries without clearing newer ones.
  The standalone plugin's `test_delivery_bounds.py` and `test_index_fallback.py`
  cover these host/plugin contracts in that plugin repository.
- The central real-user predicate and both user-message merge paths recognize the
  stable runtime-context envelope, so the synthetic row is not treated as user
  evidence or merged into genuine user text. Gateway voice and media current-turn
  boundaries use the same predicate. The standalone plugin rejects the envelope
  in checkpoint `append_user_messages` and keeps new-session root delivery as a
  separate one-time middleware path.
- The private Request Fork reuses the host-parsed `agent.api_max_retries` ceiling
  for retryable transport failures, creates a fresh independently owned client
  for every attempt, and uses the host backoff policy. Checkpoint JSON correction
  attempts remain separate from transport retries.
- Each checkpoint correction reuses the exact initial instructions, delta template,
  and frozen accepted-state baseline, followed by only the latest failed output
  and errors. Correction replaces the entire failed delta, including its valid
  unsaved changes; it is not a patch applied onto failed drafts. Parent input,
  tool schemas, cache identity, retry limits, and CAS conflict handling stay intact.
- Automatic checkpoint instructions and the manual state-tool description both
  require evidence-based updates to affected older facts when progress changes,
  preserving unresolved acceptance and valid constraints. This is model guidance,
  not a keyword-based contradiction validator or a new update schedule; empty
  lists alone do not imply missing tasks. The standalone plugin's
  `test_retry_context.py` covers prompt delivery and the real Fork transport boundary
  with offline replies in that plugin repository.
- Every successful Request Fork call emits one fail-open WARNING usage line keyed by
  `request_id`, with total prompt tokens, uncached input, cache read/write tokens,
  and cache-hit percentage. This keeps checkpoint cache behavior locally auditable
  without routing the private Fork through normal parent-request hooks.
- If all checkpoint attempts fail, diagnostic details remain in durable plugin
  state and are not injected into the model. Recovery uses the last accepted
  root, user messages, and next action when available; otherwise it gives only
  brief guidance to continue from the compression summary and latest user
  message, forbidding broad history search.

Why it matters:

- Long-running exploratory tasks must preserve their root goal, durable facts,
  constraints, and causal plan across real context compression without asking a
  weaker summarizer to invent the authoritative state.
- A checkpoint derived from a lossy chat-shaped reconstruction can silently drop
  tool schemas and function-call history; sharing the parent client or runtime
  can also close or mutate the live request. Provider-native values and explicit
  ownership make those boundaries testable.
- Runtime recovery must guide the model without being retained or later quoted
  as user-authored evidence. Profile-global delivery state must not let one
  session overwrite or acknowledge another session's recovery.

Merge protection:

- Never feed Responses-native `input` or flat `tools` back through the
  chat-to-Responses adapter. Tests must observe the final Fork transport body,
  not only a snapshot passed into compression.
- Preserve the distinction between `failed_wire`, `prepared_parent`,
  `rematerialized_after_adopt`, and `reconstructed_out_of_turn`; only the first
  represents a physically attempted provider request.
- Keep the Fork client explicit and independently closed. Do not reintroduce
  `copy.copy(agent)`, implicit primary-client lookup, parent transcript writes,
  normal middleware, or tool execution in the private Fork.
- Preserve compression/Fork parallelism while the context engine runs. After a
  successful summary, join the Checkpoint before `begin_commit`; never move the
  potentially long model wait inside the DB commit fence or back into ordinary
  `llm_request` middleware.
- Preserve generic `user-authored=false` filtering and the hidden synthetic user
  row. Do not replace it with continuity-specific Retain text matching, a
  developer role, dynamic instructions, or direct provider-payload mutation.
- Keep previous-row filtering, no-progress comparison, Memory handoff, and
  rollback snapshots on their documented separate copies. A merge that filters
  the live list or compares filtered output with an unfiltered baseline can
  silently delete context or publish a false compression boundary.
- Preserve named-delta CAS authority and the local storage retry. Runtime-context
  envelopes must never enter authoritative `root.user_messages`, and a stale
  checkpoint result must not overwrite a newer authority revision.

Validation:

- Current persistent-delivery source validation: `193 passed` across compression,
  rotation, message repair, hidden-message classification, Gateway voice/media,
  and lifecycle tests; the focused PluginManager whitelist/API suite adds
  `57 passed`.
- Standalone continuity plugin: `42 passed`; Ruff, `py_compile`, and
  `git diff --check` passed in both repositories.
- A real isolated PluginManager discovery probe loaded the copied standalone
  plugin, registered `on_compression_prepare_commit`, retained the separate
  `llm_request` middleware, and treated a missing checkpoint as a no-op without
  calling any model or touching the active Profile.
- Consecutive-compression tests verify exactly one persisted row with the newer
  revision; both in-place and rotation tests preserve `display_kind=hidden` and
  unchanged real user text. No-progress, commit-fence order, CAS retry, synthetic
  user rejection, and Gateway current-turn boundaries are covered.
- A broader unrelated Gateway media sweep reported `184 passed` and one existing
  test-double signature failure before reaching this feature's code; it was not
  changed as part of this maintenance unit.
- The earlier request-local design was historically live-verified after a
  Gateway restart. The current persistent-delivery source has not been loaded by
  the running Gateway and has no live Langfuse evidence yet.
- No Gateway restart or push was run after the mid-turn Request Fork fix; the
  final source still has no post-fix live Gateway evidence.

Upstream status: fork-only.

## Current fork delta checklist

Compared with the upstream parent of the latest completed fork sync, active fork
deltas are expected in these areas:

- Hindsight Unicode support / synchronous cache-miss Recall / P5 Recall and
  generic memory rewind lifecycle. Since 2026-09-24 the provider-side files
  (`__init__.py`, `recall_cache.py`, `recall_preprocessor.py` and their
  `tests_hermes/` regressions) live in the plugin Fork
  `CHANTXU64/hindsight` (`hindsight-integrations/hermes`, see entry 1); only
  the Hermes core touchpoints below remain in this repository:
  - `.gitignore`
  - `agent/memory_manager.py`
  - `agent/memory_provider.py`
  - `hermes_state.py`
  - `tests/hermes_state/test_hermes_state.py`
  - `tests/agent/test_memory_session_switch.py`
  - `tests/fork/test_hindsight_rewind.py`
  - `cli.py`
  - `gateway/slash_commands.py`
  - `tests/gateway/test_undo_rewind_session.py`
  - `tui_gateway/server.py`
  - `tests/tui_gateway/test_undo_command.py`
- Custom STT API plugin:
  - `plugins/qwen_stt/plugin.yaml`
  - `plugins/qwen_stt/__init__.py`
  - `tools/transcription_tools.py`
  - `agent/transcription_registry.py`
  - `tests/fork/test_custom_stt.py`
  - `tests/fork/test_qwen_stt_plugin.py`
  - `tests/tools/test_transcription.py`
  - `tests/tools/test_transcription_dotenv_fallback.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Removed custom Qwen/custom HTTP TTS regression:
  - `tests/fork/test_custom_tts_removed.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Successful STT voice-origin enrichment:
  - `gateway/run_inbound.py`
  - `tests/gateway/test_stt_config.py`
  - `tests/gateway/test_telegram_audio_vs_voice.py`
  - `tests/gateway/test_telegram_voice_v0_regressions.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Per-invocation delegation provider/model/reasoning routing:
  - `tools/delegate_tool.py`
  - `tools/delegate_tool_config.py`
  - `tools/delegate_tool_dispatch.py`
  - `tools/delegate_tool_child_run.py`
  - `tools/async_delegation.py`
  - `run_agent.py`
  - `tests/tools/test_delegate.py`
  - `tests/tools/test_delegate_control_actions.py`
  - `tests/tools/test_async_delegation.py`
  - `website/docs/user-guide/features/delegation.md`
  - `website/i18n/zh-Hans/docusaurus-plugin-content-docs/current/user-guide/features/delegation.md`
  - `docs/chantxu64/delegate-per-call-routing/README.md`
  - `docs/LOCAL_MODIFICATIONS.md`
- Current-turn context-aware Smart Approval:
  - `pyproject.toml`
  - `fork_features/__init__.py`
  - `fork_features/approval/__init__.py`
  - `fork_features/approval/policy.py`
  - `fork_features/approval/runtime.py`
  - `fork_features/approval/script_evidence.py`
  - `fork_features/approval/smart_review.py`
  - `fork_features/approval/retry_policy.py`
  - `agent/agent_runtime_helpers.py`
  - `agent/conversation_compression.py`
  - `agent/tool_executor.py`
  - `model_tools.py`
  - `tools/approval_context.py`
  - `tools/approval.py`
  - `tools/approval_smart.py`
  - `tools/tirith_security.py`
  - `tools/terminal_tool.py`
  - `tools/code_execution_tool.py`
  - `tests/fork_features/approval/test_policy_boundary.py`
  - `tests/fork_features/approval/test_runtime.py`
  - `tests/fork_features/approval/test_smart_approval_context.py`
  - `tests/tools/test_denial_retry_escalation.py`
  - `tests/tools/test_denial_circuit_breaker.py`
  - `tests/tools/test_smart_approval_injection.py`
  - `tests/tools/test_smart_approval_policy.py`
  - `tests/tools/test_execute_code_approval_cluster.py`
  - `tests/tools/test_tirith_security.py`
  - `tests/fork_features/approval/test_script_evidence.py`
  - `tests/fork_features/approval/test_smart_review.py`
  - `tests/fork_features/approval/test_retry_policy.py`
  - `tests/hermes_cli/test_gateway_restart_loop.py`
  - `tests/agent/test_run_agent.py`
  - `docs/chantxu64/current-turn-smart-approval/README.md`
  - `docs/LOCAL_MODIFICATIONS.md`
- Safe command rewrite:
  - `tools/safe_cmd_rewrite.py`
  - `tools/terminal_tool.py`
  - `tests/fork/test_safe_cmd_rewrite.py`
  - `pyproject.toml`
- Disable newly bundled skills by default when configured:
  - `fork_features/bundled_skills_policy.py`
  - `tools/skills_sync.py`
  - `hermes_cli/update_cmd.py`
  - `tests/fork/test_bundled_skills_policy.py`
  - `tests/fork/test_skills_auto_disable.py`
  - `tests/tools/test_skills_sync.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Official context replay and retained Codex prompt-cache routing:
  - `fork_features/prompt_cache_routing.py`
  - `agent/chat_completion_helpers.py`
  - `agent/transports/codex.py`
  - `agent/conversation_loop.py`
  - `agent/turn_context.py`
  - `agent/turn_iteration_prep.py`
  - `agent/turn_request_assembly.py`
  - `agent/turn_finalizer.py`
  - `agent/session_persistence.py`
  - `agent/model_metadata.py`
  - `agent/codex_responses_adapter.py`
  - `run_agent.py`
  - `gateway/run.py`
  - `gateway/session_transcript.py`
  - `hermes_state_messages.py`
  - `gateway/slash_commands.py`
  - `hermes_cli/cli_commands_mixin.py`
  - `tests/agent/test_api_content_sidecar.py`
  - `tests/agent/test_model_metadata.py`
  - `tests/agent/test_gateway_turn_sidecar.py`
  - `tests/agent/test_turn_finalizer_iteration_limit_exit.py`
  - `tests/agent/transports/test_codex_transport.py`
  - `tests/gateway/test_replay_entry_fields.py`
  - `tests/agent/test_steer.py`
  - `tests/agent/test_run_agent_codex_responses.py`
  - `tests/agent/test_codex_app_server_integration.py`
  - `tests/agent/test_codex_request_only_memory_context.py`
- Delivery-ledger session-reset boundary (retired by owner in this candidate):
  - `gateway/delivery_ledger.py` — official implementation; old Fork supersession API removed
  - `gateway/slash_commands_session.py` — official reset path, no Fork retirement call
  - `tests/gateway/test_delivery_ledger.py` — official contract
  - `tests/gateway/test_session_model_reset.py` — official contract
  - Removed: `fork_features/delivery_session_boundary.py` and its exclusive test file
- Transport disconnect classification:
  - `agent/error_classifier.py`
  - `agent/conversation_loop.py`
  - `tests/agent/test_error_classifier.py`
  - `tests/agent/test_thinking_timeout_guidance.py`
  - `tests/fork/test_transport_disconnect_classification.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Clarify attachment reply context:
  - `fork_features/clarify_attachment_reply.py`
  - `gateway/run_inbound.py`
  - `tools/clarify_gateway.py`
  - `tools/clarify_tool.py`
  - `tests/fork/test_clarify_attachment_reply.py`
  - `tests/gateway/test_clarify_active_session_bypass.py`
  - `tests/tools/test_clarify_gateway.py`
- Auditable autonomous built-in memory governance:
  - `tools/memory_tool.py`
  - `fork_features/memory_governance.py`
  - `fork_features/memory_audit.py`
  - `agent/background_review.py`
  - `agent/prompt_builder.py`
  - `agent/tool_executor.py`
  - `agent/agent_runtime_helpers.py`
  - `tests/agent/test_prompt_builder.py`
  - `tests/agent/test_memory_write_bridge.py`
  - `tests/fork/test_memory_changelog_governance.py`
  - `tests/fork_features/test_memory_governance_boundary.py`
  - `tests/tools/test_memory_tool.py`
  - `tests/tools/test_memory_tool_schema.py`
  - `tests/tools/test_write_approval.py`
  - `tests/agent/test_run_agent.py`
  - `docs/chantxu64/memory-change-governance/README.md`
  - `docs/LOCAL_MODIFICATIONS.md`
- Provider-native long-task continuity Request Fork:
  - `fork_features/request_fork/__init__.py`
  - `fork_features/request_fork/compression_lifecycle.py`
  - `fork_features/request_fork/prepared_request.py`
  - `agent/conversation_loop.py`
  - `agent/conversation_compression.py`
  - `agent/turn_api_call.py`
  - `agent/turn_api_error.py`
  - `agent/turn_context_compaction.py`
  - `agent/turn_overflow.py`
  - `agent/turn_preflight.py`
  - `agent/turn_request_assembly.py`
  - `agent/turn_finalizer.py`
  - `agent/context_compressor.py`
  - `agent/agent_runtime_helpers.py`
  - `agent/turn_context.py`
  - `agent/turn_retry_state.py`
  - `run_agent.py`
  - `gateway/slash_commands.py`
  - `hermes_cli/plugins.py`
  - `fork_features/hindsight_retain/langfuse_hindsight_export.py`
  - `tests/fork_features/test_current_request_fork.py`
  - `tests/fork_features/test_compression_lifecycle.py`
  - `tests/fork_features/test_prepared_request.py`
  - `tests/fork_features/test_long_task_continuity_hooks.py`
  - `tests/fork_features/test_long_task_continuity_recovery.py`
  - `tests/fork_features/test_plugin_state_cas.py`
  - `tests/agent/test_compression_adoption_preserves_live_tail.py`
  - `tests/agent/test_turn_retry_state.py`
  - `tests/agent/test_413_compression.py`
  - `tests/agent/test_compression_boundary_hook.py`
  - `tests/agent/test_run_agent_codex_responses.py`
  - `tests/gateway/test_compress_command.py`
  - `tests/fork/test_langfuse_hindsight_export.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Documentation:
  - `docs/LOCAL_MODIFICATIONS.md`
- Retired same-profile Telegram multi-Bot feature (do not revive):
  - `tests/fork/test_telegram_account_retirement.py`
  - `docs/chantxu64/multi-telegram-accounts/README.md`
  - `docs/LOCAL_MODIFICATIONS.md`
- Explicit browser tab selection (former first-navigation auto-new retired):
  - `fork_features/browser_tabs.py`
  - `fork_features/browser_tabs_chrome.py`
  - `fork_features/browser_daemon.py`
  - `tools/browser_tool.py`
  - `tools/browser_tool_session.py`
  - `toolsets.py`
  - `tests/fork/test_browser_tabs.py`
  - `tests/fork/test_browser_daemon_generation.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Telegram tool-progress literal-text rendering:
  - `fork_features/telegram_tool_progress.py`
  - `gateway/run.py`
  - `plugins/platforms/telegram/adapter.py`
  - `tests/fork/test_telegram_tool_progress_literal_text.py`
  - `tests/gateway/test_run_progress_topics.py`
  - `tests/gateway/test_telegram_rich_messages.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Self-contained Clarify decision cards:
  - `fork_features/clarify_decision_card.py`
  - `tools/clarify_tool.py`
  - `gateway/run_turn_runner.py`
  - `hermes_cli/cli_modal_mixin.py`
  - `tui_gateway/agent_callbacks.py`
  - `tui_gateway/server.py`
  - `tests/fork_features/test_clarify_decision_card.py`
  - `tests/tools/test_clarify_tool.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Launchd Gateway open-file ceiling (superseded by upstream configurable
  `runtime.nofile_soft_limit`; fork keeps emission regression only):
  - `tests/fork/test_launchd_open_file_limit.py`
  - `docs/LOCAL_MODIFICATIONS.md`
- Telegram in-place polling recovery replays failed final replies (candidate PR
  NousResearch/hermes-agent#146731 plus one Fork refund):
  - `gateway/platforms/base.py`
  - `gateway/run_startup.py`
  - `plugins/platforms/telegram/adapter.py`
  - `tests/gateway/test_delivery_ledger.py`
  - `tests/gateway/test_telegram_polling_health_confirmation.py`
  - `docs/LOCAL_MODIFICATIONS.md`


### 30. disk-cleanup never deletes authored work

ID: `disk-cleanup-authored-work-guard`

Status: active

Date: 2026-09-22

Depends on: none

Source boundary: logical-only

Files:

- `plugins/disk-cleanup/disk_cleanup.py` — adds `"scripts"` to `_NEVER_TRACK_TOP_LEVEL`;
  adds `_git_repo_root()` (bounded positive-only per-directory cache) and `_is_git_tracked()`,
  called as the second guard in `guess_category()` right after `is_safe_path()`.
- `tests/plugins/test_disk_cleanup_plugin.py` — `test_scripts_test_files_are_never_tracked_or_deleted`
  plus the `TestGitTrackedFilesAreNeverDisposable` class.

Intent / invariants:

The plugin classifies any file named `test_*` / `tmp_*` under `HERMES_HOME` as category
`test`, and `test` has a zero retention period — `_on_session_end` deletes it at the end of
the same turn. `scripts/` was missing from the never-track whitelist, so operational test
suites under `~/.hermes/scripts/tests/` were destroyed minutes after being written: 26
`DELETED` records in `~/.hermes/disk-cleanup/cleanup.log` between 2026-07-18 and 2026-09-22,
each one created and swept inside a single turn.

Two guards, deliberately at different levels:

- `scripts` in the whitelist protects the one directory Hermes cron actually runs scripts from.
- `_is_git_tracked()` generalizes it: a file committed to a repository is authored work
  whatever its name, so being tracked disqualifies it from every disposable category. This
  also covers repos outside `HERMES_HOME`.

Invariants that must survive a merge:

- An uncommitted `test_*` file still classifies normally — being *inside* a repo is not
  enough, only being *tracked* is. Cleanup must keep working for genuine scratch files.
- `_is_git_tracked()` runs on the `post_tool_call` hook, i.e. after every tool call. It must
  never raise (a missing/broken `git` returns False). Successful repository-root lookups are
  cached so multiple candidates in one worktree do not each run `git rev-parse`; misses are
  deliberately not cached, because the same directory may become a repository before cleanup
  revalidates it. A file committed after its first classification must survive `quick()`.

Merge decision:

- Preserve when: `guess_category()` still drives auto-deletion, or any category retains a
  zero-age deletion rule.
- Drop when: upstream gives `test` a non-zero retention period AND adds its own
  authored-work guard covering both cases above.
- Ask when: upstream restructures `_NEVER_TRACK_TOP_LEVEL` or moves category classification
  out of `guess_category()`.

Verification:

```bash
scripts/run_tests.sh tests/plugins/test_disk_cleanup_plugin.py
```

36 tests pass. The authored-work regressions were confirmed red against the respective
unpatched behavior before turning green.

Upstream status: fork-only.

Last validated: 2026-09-22, against the working tree at the time of this entry.

Feature docs: none — the two guards are self-contained and documented inline.


## Summary statistics

Documented entries: 31 major entries.

Active / current entries: 23.

Historical reverted / abandoned / superseded areas: 8.

Fork-only non-merge commits represented here: see
`git log --no-merges upstream/main..HEAD`.

<!--
Add future modifications above this summary, under either:
- Active modifications
- Historical / reverted modifications
-->


### 31. Explicit empty toolset selection

Status: removed (the Fork `none` name is retired by explicit owner decision)

ID: `explicit-empty-toolset`

Historical files:
- `toolsets.py`
- `tui_gateway/agent_factory.py`
- `tests/tools/test_toolsets.py`

Original purpose:
- Register `none` as a valid empty toolset so an explicit use of that name did
  not fall back to configured/default tools.

Current decision:
- The owner chose the official tool-selection rules and removal of this extra
  name. `toolsets.py` and its original test file now match the fixed official
  snapshot. The two exclusive name/selection cases are intentionally retired.
- The default configuration, current Cron definitions and checked local scripts
  have no discovered dependency on this name. This is a bounded usage check,
  not a guarantee about all manually invoked or external scripts.
- Old `none` inputs must no longer be treated as a no-tools guarantee: under
  official invalid-name fallback they may select configured tools instead.
- Official explicitly saved empty CLI selection with no enabled MCP servers
  remains empty; this was exercised through the actual TUI server entry. No
  live configuration was migrated and no running service was changed.

Verification:
- Name-retirement RED/GREEN and the native empty-selection probe passed after
  using the real bound TUI entry rather than its unbound implementation module.
- Original toolset tests and related TUI toolset-entry tests passed. The actual
  frozen baseline/candidate node lists map both intentionally retired cases.
- Temporary conformance probes are archived outside the candidate; no extra
  permanent negative policy was added merely to enforce this retirement.


### 32. Telegram in-place polling recovery replays failed final replies

ID: `telegram-polling-recovery-replay`

Status: active

Date: 2026-11-07

Depends on: none (reuses the official Delivery Ledger; entry 21's retired reset boundary is not revived)

Source boundary: logical-only

Files:

- `plugins/platforms/telegram/adapter.py` — upstream seam in `_record_polling_progress`: when the first
  `getUpdates` round trip of a polling generation clears a degraded send path, schedules the existing
  `_redeliver_failed_obligations_for_platform` through the Gateway's `_retain_background_task`, logging failures.
- `gateway/platforms/base.py` — upstream seam in `_finalize_delivery_obligation`: replays once after a late
  `mark_failed` when that health edge beat the write, for the same adapter only if it is Telegram, not
  degraded, and its current polling progress event is set.
- `gateway/run_startup.py` — Fork addition in `_redeliver_claimed_obligations`: a runtime replay refused
  again with a reconnect-only error releases its claim (attempt refunded) instead of `mark_failed`.
- `tests/gateway/test_delivery_ledger.py` — upstream real-SQLite race test and Discord negative test, plus
  two Fork tests for the refund.
- `tests/gateway/test_telegram_polling_health_confirmation.py` — upstream tests appended to the official file.

Intent / invariants:

Before this unit a final reply rejected with `send_path_degraded` stayed `failed` until the next Gateway
restart whenever Telegram recovered without the adapter object being replaced, because the runtime
redelivery sweep was wired only to adapter replacement. Reported case: a reply failed at 15:57 and was
delivered at 20:34 by the boot sweep, with the "gateway restarted" banner.

- Replay happens only after a confirmed getUpdates round trip of the current polling generation, only for
  Telegram on the same adapter; other platforms keep the replacement-adapter rule (a disconnected Discord
  client must not replay).
- Claims stay atomic and scoped by (platform, profile): `_owner_profile=None` and ledger `'default'` are
  equivalent; each Bot claims only its own rows. No duplicate send. Every runtime replay still carries a
  visible "may be a duplicate" marker.
- The replay task is owned by the Gateway background-task set and its failure is logged, never silent.
- Fork refund: a replay refused again with `send_path_degraded` (platform never saw the request) must not
  spend an attempt, otherwise a flapping path reaches `abandoned` after 3 cycles, which the boot sweep
  never recovers. Any other error still spends the attempt; the 3-attempt cap and 24h expiry are unchanged.
- Replayed replies are not tied to the current session. `/new` / `/reset` do not retire them (entry 21's
  owner decision to follow official behavior stands). Replay now happens within minutes instead of at the
  next restart, so such a reply can appear after a reset more often.
- Known gaps, not fixed: no timestamp is added to the replayed reply; polling recovery does not prove the
  send path works (the refund covers the refusal case); live behavior against a real network outage was not
  reproduced.

Merge decision:

- Preserve when: upstream has not merged #146731 or an equivalent fix for NousResearch/hermes-agent#123898 /
  #146794.
- Drop when: upstream merges #146731 or an equivalent and its behavior covers every invariant above. Then
  drop the two seams and keep only what upstream does not cover (the refund, if still missing); re-run the
  verification below.
- Ask user when: upstream's fix differs in trigger point, platform scope, attempt-refund rule or profile
  normalisation (`retry_not_before`, `sweep_failed_for_runtime`), or changes the replay marker.

Verification:

```bash
# Use the checkout's .venv Python with an isolated HERMES_HOME; scripts/run_tests.sh rebuilds the
# environment on this machine and trips the real-home guard, so it was not used for this entry.
cd ~/.hermes/hermes-agent && env -u HERMES_HOME TZ=UTC LANG=C.UTF-8 PYTHONHASHSEED=0 \
  .venv/bin/python -m pytest tests/gateway/test_delivery_ledger.py \
  tests/gateway/test_telegram_polling_health_confirmation.py \
  tests/gateway/test_telegram_polling_progress.py tests/gateway/test_telegram_send_path_health.py \
  tests/gateway/test_telegram_network_reconnect.py tests/gateway/test_queued_final_ledger.py \
  tests/gateway/test_restart_redelivery_dedup.py -q -p no:cacheprovider
```

Result at entry time: 18 ledger / Telegram-recovery files, baseline 159 passed / 3 skipped / 0 failed;
with this unit 166 passed / 3 skipped / 0 failed. The refund test was confirmed RED by disabling only the
refund branch. A read-only independent review (Opus 5.5) found no blocking issue in the upstream patch and
raised the abandoned-attempt case, which the refund addresses. Candidate source verification only: takes
effect after a Gateway restart.

Upstream status: candidate exists `NousResearch/hermes-agent#146731` (open, community-authored, no
maintainer approval; head `208ea188529a972b049cc2202e02ad44e13c9110`); issues #123898 and #146794 open.

Last validated: upstream `122fc40fb0` (fetched 2026-11-07, 476 commits ahead of the Fork base); Fork `ec29d77328`.

Feature docs: none — the behavior is small and the invariants are recorded here.
