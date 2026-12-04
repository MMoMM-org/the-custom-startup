---
title: "Phase 1: Context status provider"
status: completed
version: "1.0"
phase: 1
---

# Phase 1: Context status provider

## Phase Context

**GATE**: Read all referenced files before starting this phase.

**Specification References**:
- `[ref: SDD/Constraints; lines: 34-42]`
- `[ref: SDD/Building Block View/Components; lines: 246-283]`
- `[ref: SDD/Internal API Changes; lines: 376-404]`
- `[ref: SDD/Application Data Models; lines: 406-425]`
- `[ref: SDD/Implementation Examples; lines: 450-537]`
- `[ref: SDD/Error Handling; lines: 579-586]`
- `[ref: SDD/Complex Logic; lines: 588-603]`
- `[ref: SDD/Architecture Decisions ADR-1, ADR-4, ADR-5, ADR-6, ADR-8, ADR-9]`
- `plugins/tcs-helper/scripts/lib/checkpoint.py` (pattern, and the switch reader that moves)

**Key Decisions**:
- ADR-1: one self-contained file; it must not import `lib.tcs_config` or `lib.checkpoint` (statusline copies it alone).
- ADR-4: precedence env → highest scope with any window (per-model before top-level) → default; ids normalised; < 100K ignored; capped at the model window.
- ADR-5: `COMPACT_MARGIN = 33_000`; percent = round(tokens × 100 / compact_at), may exceed 100.
- ADR-6: transcript tail read ≤ 4 MB; newest non-sidechain assistant usage; newer `compact_boundary` → unknown.
- ADR-8: `lib/tcs_config.py` replaces `checkpoint._read_switch`; `checkpoint.enabled()` results unchanged.
- ADR-9: logging writes `$CLAUDE_PLUGIN_DATA/context-status.jsonl` only when the variable is set.

**Dependencies**:
- None (first phase).

---

## Tasks

Establishes the single context-status capability (resolver, transcript reader, CLI) and the shared `[tcs]` reader that the surfaces in Phase 2 consume.

- [x] **T1.1 Shared `[tcs]` reader** `[activity: backend-api]` `[parallel: true]` `[component: tcs-helper]`

  1. Prime: SDD ADR-8 and Internal API Changes (`read_tcs_value`, `read_tcs_bool`, `read_tcs_int`) `[ref: SDD/Internal API Changes; lines: 398-404]`; `lib/checkpoint.py` lines 28-87 (reader) and 8-11 (debt note)
  2. Test: repo file wins over global; missing key → None; comments and other sections ignored; `[[array]]` sections ignored; bool accepts only bare `true`/`false`; int rejects non-numeric and out-of-range (1..100 for the nudge); unreadable file → None; existing `test_compaction_checkpoint_lib.py` switch tests pass unchanged against `checkpoint.enabled()`
  3. Implement: create `plugins/tcs-helper/scripts/lib/tcs_config.py`; make `checkpoint.enabled()` delegate to `read_tcs_bool(root, 'compaction_checkpoint')`; remove `_read_switch`; move the debt note to `tcs_config.py`, naming `prompt_eval.py` as the remaining second reader
  4. Validate: `pytest -q tests/tcs-helper`; no behaviour change in spec 026 tests
  5. Success: one `[tcs]` reader in tcs-helper `[ref: SDD/ADR-8]`; spec 026 switch results identical `[ref: SDD/Implementation Boundaries]`

- [x] **T1.2 Window resolver and payload status** `[activity: backend-api]` `[parallel: true]` `[component: tcs-helper]`

  1. Prime: SDD Example "Window resolution" with its traced walkthrough `[ref: SDD/Implementation Examples; lines: 452-491]`; ContextStatus model `[ref: SDD/Application Data Models; lines: 406-425]`
  2. Test: native-1M default → 400,000 / 367,000 / 100% at 367,000 (PRD/AC-1.1); per-model 1M → 967,000 (AC-1.2); env `200000`, `200k`, `1M` wins over all settings, `50000` is raised to 100,000, garbage falls through to settings (AC-1.3); per-model beats top-level in the same scope, and a higher scope beats a lower one (AC-1.4); 200K model → 200,000 (AC-1.5); `current_usage` sum is the token figure, null/all-zero → unknown `no_usage` (AC-1.6); every known status carries `source` and, for settings, `scope` (AC-1.10); normalisation of `[1m]`, `-YYYYMMDD`, `@YYYYMMDD`, `-v1:0`, `anthropic/`, `us.anthropic.` on model ids and on `modelSettings` keys; native-1M by version (`claude-sonnet-6` and `claude-opus-4-7` yes, `claude-opus-4-6` and legacy `claude-3-7-sonnet` no); unrecognised family without env/settings window → unknown `no_model` in statusline mode too; a scope with only unparseable values is skipped; percent rounds half up (e.g. 50.5 → 51); `CLAUDE_CODE_DISABLE_1M_CONTEXT=1`; value above the window capped; malformed settings file skipped; `CLAUDE_CONFIG_DIR` honoured for the user scope
  3. Implement: create `plugins/tcs-helper/scripts/lib/context_status.py` with constants (`COMPACT_MARGIN`, `MIN_WINDOW`, `NATIVE_1M_FROM`, `AUTO_ON_NATIVE_1M`), `normalise`, `family_version`, `is_native_1m`, `parse_size`, `clamp`, `load_scopes(project_dir)` (managed macOS/Linux paths, `.claude/settings.local.json`, `.claude/settings.json`, user settings), `resolve`, `status_from_payload`, ContextStatus as a plain dict/dataclass-free structure (3.8)
  4. Validate: unit tests pass; module imports nothing outside the standard library; no I/O at import time
  5. Success: AC-1.1–1.6 and 1.10 green `[ref: PRD/AC-1.1–1.6, 1.10]`; traced walkthrough values reproduced in tests `[ref: SDD/Implementation Examples]`

- [x] **T1.3 Transcript reader, session status and CLI** `[activity: backend-api]` `[component: tcs-helper]`

  1. Prime: SDD Example "Transcript reader", session-mode window rule, Internal API Changes (CLI modes and formats), Data Storage Changes (`context-status.jsonl`) `[ref: SDD/Implementation Examples; lines: 493-524]` `[ref: SDD/Internal API Changes; lines: 376-396]` `[ref: SDD/Data Storage Changes; lines: 355-374]`
  2. Test: fixtures in the real line shape (`tests/tcs-helper/fixtures/transcripts/`): newest main-chain usage wins over older and over sidechain lines (AC-1.7); newer `compact_boundary` → `after_compaction` (AC-1.8); missing file, empty file, garbage lines, no usage → unknown with reason, exit 0 (AC-1.9); file larger than one block and than 4 MB cap; model id taken from the usage line; `--session` locates `<config>/projects/*/<id>.jsonl`; `--format line` text (≤ 100 chars, K units rounded half up, `~`) and the unknown text; unrecognised model with no env/settings window → `no_model`; `--format percent` → `"<percent> <source>"` or empty; `--statusline` reads stdin; `--log skill` appends one allow-listed JSON line (single `O_APPEND` write, < 4 KB) only when `CLAUDE_PLUGIN_DATA` is set; any internal exception → unknown output, exit 0
  3. Implement: extend `lib/context_status.py` with `reverse_lines`, `latest_usage`, `context_window_for_model`, `status_from_transcript`, `find_transcript`, `format_line`, `format_percent`, `log_status_event`, and a `main(argv)` under `if __name__ == "__main__"`
  4. Validate: unit + CLI subprocess tests pass (`python3 lib/context_status.py ...` from a temp copy outside the plugin, proving self-containment)
  5. Success: AC-1.7–1.9 green `[ref: PRD/AC-1.7–1.9]`; CLI contract as specified `[ref: SDD/Internal API Changes]`; no conversation text in the log `[ref: SDD/System-Wide Patterns]`

- [x] **T1.4 Phase Validation** `[activity: validate]`

  - Run `pytest -q tests/tcs-helper` and the full `pytest -q -rs` against the baseline. Verify the provider file has no `lib.` imports, uses Python 3.8 syntax only (no `X | Y` type unions, no `match`, no 3.9+ builtins such as `str.removeprefix`), and that spec 026 tests are unchanged and green.
