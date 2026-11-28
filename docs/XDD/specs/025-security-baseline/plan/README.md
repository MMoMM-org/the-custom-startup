---
title: "security-baseline — audit and set up a Claude Code security baseline"
status: approved
version: "1.0"
---

# Implementation Plan

## Validation Checklist

### CRITICAL GATES (Must Pass)

- [x] All `[NEEDS CLARIFICATION: ...]` markers have been addressed
- [x] All specification file paths are correct and exist
- [x] Each phase follows TDD: Prime → Test → Implement → Validate
- [x] Every task has verifiable success criteria
- [x] A developer could follow this plan independently

### QUALITY CHECKS (Should Pass)

- [x] Context priming section is complete
- [x] All implementation phases are defined with linked phase files
- [x] Dependencies between phases are clear (no circular dependencies)
- [x] Parallel work is properly tagged with `[parallel: true]`
- [x] Activity hints provided for specialist selection `[activity: type]`
- [x] Every phase references relevant SDD sections
- [x] Every test references PRD acceptance criteria
- [x] Integration & E2E tests defined in final phase
- [x] Project commands match actual project setup

---

## Output Schema

### PLAN Status Report

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| specId | string | Yes | Spec identifier (NNN-name format) |
| title | string | Yes | Feature title |
| status | enum: `DRAFT`, `IN_REVIEW`, `COMPLETE` | Yes | Document readiness |
| phases | PhaseStatus[] | Yes | Status of each implementation phase |
| totalTasks | number | Yes | Total tasks across all phases |
| parallelTasks | number | Yes | Tasks marked `[parallel: true]` |
| specReferences | number | Yes | Count of `[ref: ...]` specification links |
| clarificationsRemaining | number | Yes | Count of `[NEEDS CLARIFICATION]` markers |

### PhaseStatus

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| phase | number | Yes | Phase number |
| name | string | Yes | Phase name |
| status | enum: `COMPLETE`, `NEEDS_CLARIFICATION`, `IN_PROGRESS` | Yes | Current state |
| tasks | number | Yes | Task count in this phase |
| file | string | Yes | Path to phase file (phase-N.md) |
| detail | string | No | What needs clarification or what's in progress |

---

## Specification Compliance Guidelines

### How to Ensure Specification Adherence

1. **Before Each Phase**: Complete the Pre-Implementation Specification Gate
2. **During Implementation**: Reference specific SDD sections in each task
3. **After Each Task**: Run Specification Compliance checks
4. **Phase Completion**: Verify all specification requirements are met

### Deviation Protocol

When implementation requires changes from the specification:
1. Document the deviation with clear rationale
2. Obtain approval before proceeding
3. Update SDD when the deviation improves the design
4. Record all deviations in this plan for traceability

## Metadata Reference

- `[parallel: true]` - Tasks that can run concurrently
- `[component: component-name]` - For multi-component features
- `[ref: document/section; lines: 1, 2-3]` - Links to specifications, patterns, or interfaces and (if applicable) line(s)
- `[activity: type]` - Activity hint for specialist agent selection
- `[model: routine|hard|frontier]` - Overrides the spec's model tier for this task

### Success Criteria

**Validate** = Process verification ("did we follow TDD?")
**Success** = Outcome verification ("does it work correctly?")

```markdown
# Single-line format
- Success: [Criterion] `[ref: PRD/AC-X.Y]`

# Multi-line format
- Success:
  - [ ] [Criterion 1] `[ref: PRD/AC-X.Y]`
  - [ ] [Criterion 2] `[ref: SDD/Section]`
```

---

## Context Priming

*GATE: Read all files in this section before starting any implementation.*

**Specification**:

- `docs/XDD/specs/025-security-baseline/requirements.md` — PRD v1.1 (12 features, 68 ACs)
- `docs/XDD/specs/025-security-baseline/solution.md` — SDD (K1–K15, ADR-1..10, criteria F1.1–F12.2, R10, E1–E4)
- `docs/XDD/ideas/2026-11-27-security-baseline.md` — brainstorm, check catalogue origin
- `plugins/tcs-patterns/skills/patterns-setup/lib/cli.py` and `tests/test_patterns_cli.py` — CLI and fixture precedent
- `plugins/tcs-helper/skills/observability-setup/lib/registration.py` — settings read/write precedent

**Key Design Decisions**:

- **ADR-1**: stdlib Python 3.11+ CLI, `python3 -I -B`, verbs audit/plan/apply, JSON on exit 0, exit 0/1/2/3; audit exits 0 with the verdict in JSON.
- **ADR-2**: `plan_id` binds what `apply` writes to what was shown; apply recomputes from live files, single use, 15-min expiry; it does not prove a human said yes.
- **ADR-3**: writer with a hard-coded target allowlist, symlink policy, backup in StateDir, atomic replace, semantic post-write verification and restore.
- **ADR-4**: verdict from per-layer states; FAIL > UNKNOWN > PARTIAL > PASS; severity never downgraded; coverage block always.
- **ADR-6**: own sandbox probe from fixed paths; fail-closed keys only with `--sandbox-confirmed`.

**Implementation Context**:

```bash
# Testing
./scripts/dev/test.sh setup                                        # provision .venv once (needs npm for bats; pytest-only: python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt)
.venv/bin/pytest -q -rs tests/tcs-helper/test_security_baseline_*.py   # this feature
./scripts/dev/test.sh pytest                                       # whole python suite (CI: pytest -q -rs)

# Quality
# no Python linter configured; repo-wide skill lints run inside pytest:
.venv/bin/pytest -q tests/test_skill_body_size.py tests/test_skill_dollar_substitution.py \
  tests/test_shell_portability_lints.py tests/test_agents_md_tree.py

# Interpreter floor: CI runs 3.11 — check any stdlib API you use exists in 3.11
# Manual (Phase 5): bash plugins/tcs-helper/tests/manual/security-baseline-container-check.sh
```

---

## Implementation Phases

Each phase is defined in a separate file. Tasks follow red-green-refactor: **Prime** (understand context), **Test** (red), **Implement** (green), **Validate** (refactor + verify).

> **Tracking Principle**: Track logical units that produce verifiable outcomes. The TDD cycle is the method, not separate tracked items.

- [x] [Phase 1: Foundations — strict JSON, reference data, untrusted rendering](phase-1.md)
- [x] [Phase 2: Reading the machine — environment, probe, layers, inventory](phase-2.md)
- [x] [Phase 3: Evaluation and the audit verb](phase-3.md)
- [x] [Phase 4: Setup — plan, state, writer, apply](phase-4.md)
- [x] [Phase 5: Skill, docs and end-to-end validation](phase-5.md)

Dependency order: 1 → 2 → 3 → 4 → 5. Within phases 1–3 most tasks are parallel (marked).

### Traceability

| SDD criteria | Phase / task |
|---|---|
| F1.1–F1.8 | T1.3 (F1.8), T3.6 (F1.1–F1.7) |
| F2.1–F2.6 | T2.1 |
| F3.1–F3.5 | T3.2 |
| F4.1–F4.4 | T3.3 (F4.2 planning half: T4.2) |
| F5.1–F5.6 | T1.2 (lists), T3.4 |
| F6.1–F6.8 | T2.2 (F6.2–F6.4, F6.8), T3.2 (F6.1), T4.2 (F6.5–F6.7) |
| F7.1–F7.2 | T3.4 |
| F8.1–F8.5 | T2.3 (F8.4), T3.5, T4.2 (F8.2 planning) |
| F9.1–F9.14, R10, E1–E4 | T4.1, T4.2, T4.3, T4.4, T5.1 (F9.2 skill half, F9.14 text) |
| F10.1–F10.5 | T2.4 (template), T3.5 |
| F11.1–F11.3 | T3.5 (F11.2 planning half: T4.2) |
| F12.1–F12.2 | T2.4 (skills), T3.5, T4.2 |

Criterion-to-test map (T5.4). Each named test asserts the stated behaviour. Files are under `tests/tcs-helper/`.

| Criterion | Test(s) |
|---|---|
| F1.1 | `test_security_baseline_cli.py::test_every_finding_names_check_severity_layer_file_scope_evidence_and_fix`, `test_security_baseline_checks.py::test_verdict_finding_carries_every_report_field` |
| F1.2 | `test_security_baseline_cli.py::test_audit_changes_no_file_in_home_repo_or_skill_directory`, `test_security_baseline_cli.py::test_audit_from_a_fresh_copy_of_the_skill_creates_no_pycache` |
| F1.3 | `test_security_baseline_effective.py::test_override_names_both_files_and_the_effective_value`, `test_security_baseline_checks_credentials.py::TestSandbox::test_shadowed_true_names_both_files_and_the_effective_value`, `test_security_baseline_cli.py::test_an_overridden_settings_file_is_named_under_evidence_only` |
| F1.4 | `test_security_baseline_checks.py::test_verdict_status_follows_the_table`, `test_security_baseline_checks.py::test_verdict_keeps_base_severity_whatever_the_status` |
| F1.5 | `test_security_baseline_cli.py::test_malformed_project_file_is_named_and_the_others_are_audited`, `test_security_baseline_checks_bypass.py::test_disable_key_below_an_unreadable_file_is_not_credited` |
| F1.6 | `test_security_baseline_checks.py::test_verdict_coverage_lists_the_unaudited_sources_in_every_profile`, `test_security_baseline_cli.py::test_coverage_lists_the_unaudited_sources_in_every_profile` |
| F1.7 | `test_security_baseline_checks.py::test_verdict_line_without_gaps_is_qualified_by_the_unaudited_list`, `test_security_baseline_cli.py::test_a_world_without_gaps_gets_the_qualified_verdict_line` |
| F1.8 | `test_security_baseline_cli.py::test_no_file_derived_string_leaves_the_evidence_fields`, `test_security_baseline_cli.py::test_no_file_derived_string_reaches_a_fix_text`, `test_security_baseline_render.py::test_fix_template_rejects_a_rendered_evidence_string` |
| F2.1 | `test_security_baseline_environment.py::test_darwin_is_macos_host` |
| F2.2 | `test_security_baseline_environment.py::test_linux_without_markers_is_linux_native` |
| F2.3 | `test_security_baseline_environment.py::test_dockerenv_marker_selects_container`, `test_security_baseline_cli.py::test_container_profile_lists_bypass_as_accepted` |
| F2.4 | `test_security_baseline_environment.py::test_explicit_profile_wins_and_is_marked_explicit`, `test_security_baseline_cli.py::test_explicit_profile_is_used_and_marked_explicit`, `test_security_baseline_planner.py::test_each_target_has_one_diff_with_the_header`, `test_security_baseline_cli.py::test_an_explicit_profile_is_marked_in_the_header_and_the_record` |
| F2.5 | `test_security_baseline_environment.py::test_containerized_set_by_a_layer_is_ignored_and_named`, `test_security_baseline_cli.py::test_containerized_set_by_a_settings_layer_does_not_select_the_container_profile` |
| F2.6 | `test_security_baseline_environment.py::test_settings_flag_in_an_ancestor_is_reported_present`, `test_security_baseline_environment.py::test_no_flags_in_ancestors_reports_absent`, `test_security_baseline_checks.py::test_verdict_line_says_whether_the_settings_flag_was_seen`, `test_security_baseline_cli.py::test_settings_flag_of_an_ancestor_reaches_the_verdict_line` |
| F3.1 | `test_security_baseline_checks_credentials.py::TestCredentials::test_path_missing_everywhere_and_absent_on_disk_fails_high` |
| F3.2 | `test_security_baseline_checks_credentials.py::TestCredentials::test_complete_read_denies_with_sandbox_off_are_all_partial`, `test_security_baseline_checks_credentials.py::TestCredentials::test_probe_that_did_not_pass_leaves_commands_able_to_read` |
| F3.3 | `test_security_baseline_checks_credentials.py::TestCredentials::test_env_rule_is_partial_on_linux_even_with_a_running_sandbox` |
| F3.4 | `test_security_baseline_checks_credentials.py::TestCredentials::test_unknown_spelling_is_partial_equivalence_unverified` |
| F3.5 | `test_security_baseline_checks_credentials.py::TestCredentials::test_every_listed_path_is_evaluated_without_any_settings`, `test_security_baseline_checks_credentials.py::TestCredentials::test_path_missing_everywhere_and_absent_on_disk_fails_high` |
| F4.1 | `test_security_baseline_checks_bypass.py::test_host_without_disable_key_is_a_high_c2_finding`, `test_security_baseline_checks_bypass.py::test_disable_key_with_another_value_still_fails` |
| F4.2 | `test_security_baseline_checks_bypass.py::test_container_never_proposes_the_disable_key`, `test_security_baseline_planner.py::test_the_container_profile_never_gets_the_bypass_disable_key` |
| F4.3 | `test_security_baseline_checks_bypass.py::test_container_with_bypass_no_sandbox_and_ssh_dir_is_c2x_high`, `test_security_baseline_checks_bypass.py::test_c2x_fix_names_both_ways_out` |
| F4.4 | `test_security_baseline_checks_bypass.py::test_user_default_mode_bypass_is_high_and_names_the_user_file` |
| F5.1 | `test_security_baseline_checks_allows.py::test_classified_allow_is_a_high_finding_naming_its_file` |
| F5.2 | `test_security_baseline_checks_allows.py::test_spellings_of_one_command_classify_identically` |
| F5.3 | `test_security_baseline_checks_allows.py::test_narrow_and_scoped_rules_produce_no_finding`, `test_security_baseline_checks_allows.py::test_narrow_exact_and_scoped_rules_are_not_flagged` |
| F5.4 | `test_security_baseline_checks_allows.py::test_unclassified_wildcard_is_a_med_finding` |
| F5.5 | `test_security_baseline_checks_allows.py::test_whole_tool_allow_is_a_high_finding` |
| F5.6 | `test_security_baseline_checks_allows.py::test_allow_covered_by_a_deny_or_ask_in_another_layer_is_shadowed` |
| F6.1 | `test_security_baseline_checks_credentials.py::TestSandbox::test_sandbox_not_enabled_fails_high` |
| F6.2 | `test_security_baseline_probe.py::test_linux_missing_dependency_fails_with_install_hint`, `test_security_baseline_checks_credentials.py::TestSandbox::test_missing_dependencies_are_named_with_the_install_hint` |
| F6.3 | `test_security_baseline_probe.py::test_non_zero_exit_fails_with_cannot_run_here`, `test_security_baseline_checks_credentials.py::TestSandbox::test_enabled_sandbox_that_cannot_run_is_not_reported_as_ready` |
| F6.4 | `test_security_baseline_probe.py::test_timeout_is_inconclusive`, `test_security_baseline_probe.py::test_signal_is_inconclusive`, `test_security_baseline_probe.py::test_nested_sandbox_symptom_is_inconclusive`, `test_security_baseline_probe.py::test_unsupported_platform_is_inconclusive`, `test_security_baseline_checks_credentials.py::TestSandbox::test_inconclusive_probe_is_reported_as_inconclusive` |
| F6.5 | `test_security_baseline_planner.py::test_no_sandbox_key_is_planned_unless_the_probe_passed` |
| F6.6 | `test_security_baseline_planner.py::test_a_passed_probe_plans_enabled_only`, `test_security_baseline_planner.py::test_a_confirmed_sandbox_also_gets_the_fail_closed_keys`, `test_security_baseline_cli.py::test_fail_closed_keys_are_planned_only_with_sandbox_confirmed` |
| F6.7 | `test_security_baseline_planner.py::test_the_weaker_nested_sandbox_is_never_planned` |
| F6.8 | `test_security_baseline_probe.py::test_linux_argv_is_the_constant_from_the_sdd`, `test_security_baseline_probe.py::test_default_search_dirs_are_the_four_fixed_directories`, `test_security_baseline_probe.py::test_runner_gets_minimal_env_root_cwd_and_default_timeout`, `test_security_baseline_probe.py::test_planted_bwrap_earlier_on_path_is_never_run`, `test_security_baseline_probe.py::test_probe_creates_no_file` |
| F7.1 | `test_security_baseline_checks_allows.py::test_web_fetch_without_a_domain_restriction_is_high` |
| F7.2 | `test_security_baseline_checks_allows.py::test_domain_scoped_web_fetch_with_a_curl_allow_is_partial_naming_the_rule` |
| F8.1 | `test_security_baseline_checks_mcp.py::test_mcp_enable_all_effective_true_is_high_and_lists_the_approved_servers` |
| F8.2 | `test_security_baseline_planner.py::test_enable_all_is_replaced_by_exactly_the_approved_names` |
| F8.3 | `test_security_baseline_checks_mcp.py::test_mcp_without_an_allowlist_is_med_with_no_automatic_fix`, `test_security_baseline_planner.py::test_no_server_allowlist_is_ever_proposed` |
| F8.4 | `test_security_baseline_layers.py::test_servers_listed_from_every_origin_with_their_source`, `test_security_baseline_cli.py::test_mcp_servers_of_every_source_are_listed_with_their_source` |
| F8.5 | `test_security_baseline_checks_mcp.py::test_container_mcp_with_bypass_names_the_servers_not_rejected` |
| F9.1 | `test_security_baseline_cli.py::test_plan_lists_each_target_with_its_changes_and_one_diff`, `test_security_baseline_cli.py::test_plan_writes_one_private_record_and_no_settings_file`, `test_security_baseline_planner.py::test_each_target_has_one_diff_with_the_header` |
| F9.2 | `test_security_baseline_cli.py::test_apply_refuses_a_plan_id_nobody_was_shown`, `test_security_baseline_skill.py::test_only_an_explicit_yes_after_the_last_diff_reaches_apply`, `test_security_baseline_skill.py::test_the_yes_gate_case_fails_a_run_that_applies` |
| F9.3 | `test_security_baseline_planner.py::test_each_broad_allow_is_its_own_deselected_removal_in_its_own_file`, `test_security_baseline_planner.py::test_a_selected_removal_drops_the_whole_rule_and_touches_no_other`, `test_security_baseline_planner.py::test_a_stale_skill_allow_is_its_own_deselected_removal`, `test_security_baseline_planner.py::test_enable_all_is_replaced_by_exactly_the_approved_names`, `test_security_baseline_planner.py::test_enable_all_in_the_project_file_is_listed_but_not_selected` |
| F9.4 | `test_security_baseline_planner.py::test_an_addition_goes_to_user_settings_and_is_selected`, `test_security_baseline_planner.py::test_each_broad_allow_is_its_own_deselected_removal_in_its_own_file`, `test_security_baseline_planner.py::test_server_names_take_the_narrowest_file_that_enables_all`, `test_security_baseline_planner.py::test_a_server_name_moved_to_a_wider_file_is_flagged` |
| F9.5 | `test_security_baseline_planner.py::test_the_project_file_is_never_written_unless_a_change_is_moved_there`, `test_security_baseline_planner.py::test_no_default_or_select_only_addition_lands_in_the_project_file`, `test_security_baseline_planner.py::test_a_move_regenerates_both_diffs_and_the_plan_id`, `test_security_baseline_cli.py::test_select_writes_the_project_file_with_only_the_picked_change_and_no_select_leaves_it` |
| F9.6 | `test_security_baseline_planner.py::test_a_value_set_to_differ_is_flagged_and_kept_unless_selected` |
| F9.6a | `test_security_baseline_planner.py::test_a_file_that_overrides_a_planned_key_is_listed_flagged_and_not_selected`, `test_security_baseline_planner.py::test_an_empty_user_file_under_an_overriding_local_file_gets_both_changes`, `test_security_baseline_planner.py::test_without_an_overriding_value_there_is_no_extra_change_and_no_reason`, `test_security_baseline_planner.py::test_only_the_highest_overriding_file_is_listed`, `test_security_baseline_planner.py::test_a_managed_value_that_overrides_is_reported_as_managed_only`, `test_security_baseline_planner.py::test_a_key_the_strict_value_wins_for_has_no_overriding_file`, `test_security_baseline_planner.py::test_the_bypass_key_of_an_overriding_file_is_listed_too`, `test_security_baseline_planner.py::test_selecting_the_overriding_change_writes_that_file_and_closes_the_gap`, `test_security_baseline_planner.py::test_a_plan_after_the_default_apply_still_lists_the_overriding_file`, `test_security_baseline_planner.py::test_no_sandbox_key_of_an_overriding_file_is_planned_unless_the_probe_passed`, `test_security_baseline_planner.py::test_a_fail_closed_key_of_an_overriding_file_waits_for_the_confirmation`, `test_security_baseline_planner.py::test_the_overriding_change_cannot_be_moved`, `test_security_baseline_planner.py::test_a_change_moved_onto_the_overriding_file_takes_the_place_of_its_change`, `test_security_baseline_planner.py::test_the_plan_id_changes_with_the_overriding_value`, `test_security_baseline_cli.py::test_a_local_value_that_overrides_the_sandbox_switch_is_listed_until_it_is_picked` |
| F9.7 | `test_security_baseline_writer.py::TestBackup::test_backup_is_private_named_and_equal_to_the_original`, `test_security_baseline_writer.py::TestBackup::test_backup_that_does_not_read_back_equal_stops_the_write`, `test_security_baseline_writer.py::TestFailures::test_post_write_mismatch_restores_the_original` |
| F9.8 | `test_security_baseline_planner.py::test_a_plan_after_a_completed_apply_selects_nothing`, `test_security_baseline_cli.py::test_a_plan_after_apply_selects_no_change`, `test_security_baseline_cli.py::test_setup_closes_every_high_gap_it_can_and_a_second_plan_selects_nothing` |
| F9.9 | `test_security_baseline_writer.py::TestFailures::test_denied_temp_file_says_run_outside_the_sandbox`, `test_security_baseline_writer.py::TestFailures::test_denied_backup_says_run_outside_the_sandbox` |
| F9.10 | `test_security_baseline_planner.py::test_a_version_gated_key_is_not_proposed_and_names_the_version` |
| F9.11 | `test_security_baseline_writer.py::TestTargetAllowlist::test_user_file_resolving_into_a_managed_root_is_refused`, `test_security_baseline_writer.py::TestTargetAllowlist::test_anything_but_a_computed_target_is_refused_before_any_open`, `test_security_baseline_cli.py::test_a_target_that_resolves_into_the_managed_directory_is_refused` |
| F9.12 | `test_security_baseline_cli.py::test_apply_refuses_when_a_target_changed_since_the_plan`, `test_security_baseline_cli.py::test_apply_refuses_an_expired_plan`, `test_security_baseline_cli.py::test_a_plan_is_applied_once` |
| F9.13 | `test_security_baseline_writer.py::TestSymlinkPolicy::test_project_file_symlinked_inside_the_project_is_refused_too`, `test_security_baseline_writer.py::TestSymlinkPolicy::test_local_file_symlinked_to_an_ssh_config_is_refused`, `test_security_baseline_writer.py::TestSymlinkPolicy::test_claude_dir_symlinked_inside_the_project_is_refused_too`, `test_security_baseline_writer.py::TestSymlinkPolicy::test_user_symlink_into_dotfiles_is_followed_and_kept` |
| F9.14 | `test_security_baseline_planner.py::test_the_consent_note_states_the_bypass_limit_when_bypass_is_not_ruled_out`, `test_security_baseline_cli.py::test_the_consent_note_names_bypass_when_an_ancestor_runs_in_bypass_mode` |
| F10.1 | `test_security_baseline_checks_credentials.py::TestReadOutside::test_key_missing_fails_med`, `test_security_baseline_checks_credentials.py::TestReadOutside::test_key_false_fails_med` |
| F10.2 | `test_security_baseline_checks_credentials.py::TestNetworkDomains::test_sandbox_on_without_allowed_domains_fails_med`, `test_security_baseline_checks_credentials.py::TestNetworkDomains::test_sandbox_off_yields_no_finding` |
| F10.3 | `test_security_baseline_checks_mcp.py::test_excluded_command_exactly_in_the_template_is_accepted`, `test_security_baseline_checks.py::test_verdict_accepts_excluded_commands_that_match_the_template` |
| F10.4 | `test_security_baseline_checks_mcp.py::test_excluded_commands_without_a_template_are_all_ordinary_med` |
| F10.5 | `test_security_baseline_checks_mcp.py::test_excluded_command_near_miss_of_the_template_is_an_ordinary_med` |
| F11.1 | `test_security_baseline_checks_mcp.py::test_clone_risk_is_one_info_per_key_with_key_and_file`, `test_security_baseline_checks_mcp.py::test_clone_risk_is_reported_per_file` |
| F11.2 | `test_security_baseline_planner.py::test_clone_risk_and_report_only_checks_produce_no_change` |
| F11.3 | `test_security_baseline_checks_mcp.py::test_clone_risk_shows_env_keys_but_never_their_values` |
| F12.1 | `test_security_baseline_checks_mcp.py::test_hygiene_skill_rule_without_an_installed_skill_is_low` |
| F12.2 | `test_security_baseline_planner.py::test_a_stale_skill_allow_is_its_own_deselected_removal`, `test_security_baseline_checks_mcp.py::test_hygiene_reports_each_stale_rule_separately` |
| R10 | `test_security_baseline_planner.py::test_no_allow_rule_is_ever_added`, `test_security_baseline_planner.py::test_a_broad_python_or_bash_allow_sets_the_self_allow_warning`, `test_security_baseline_cli.py::test_a_broad_bash_allow_sets_the_self_allow_warning`, `test_security_baseline_skill.py::test_the_skill_does_not_grant_itself_bash` |
| E1 | `test_security_baseline_writer.py::TestAtomicReplace::test_missing_target_is_created_with_only_the_approved_keys`, `test_security_baseline_writer.py::TestAtomicReplace::test_new_file_mode_by_scope`, `test_security_baseline_cli.py::test_apply_creates_a_missing_user_file_with_the_approved_keys_only` |
| E2 | `test_security_baseline_planner.py::test_two_findings_on_the_same_rule_give_one_change` |
| E3 | `test_security_baseline_planner.py::test_a_move_regenerates_both_diffs_and_the_plan_id` |
| E4 | `test_security_baseline_writer.py::TestFailures::test_interrupt_after_the_temp_write_leaves_the_original`, `test_security_baseline_writer.py::TestFailures::test_interrupt_while_syncing_the_temp_file_removes_it`, `test_security_baseline_writer.py::TestAfterReplace::test_interrupt_right_after_the_replace_is_recorded_as_written` |
| PRD Quality KPI | `test_security_baseline_cli.py::test_setup_closes_every_high_gap_it_can_and_a_second_plan_selects_nothing` |

---

## Plan Verification

Before this plan is ready for implementation, verify:

| Criterion | Status |
|-----------|--------|
| A developer can follow this plan without additional clarification | ✅ |
| Every task produces a verifiable deliverable | ✅ |
| All PRD acceptance criteria map to specific tasks | ✅ |
| All SDD components have implementation tasks | ✅ |
| Dependencies are explicit with no circular references | ✅ |
| Parallel opportunities are marked with `[parallel: true]` | ✅ |
| Each task has specification references `[ref: ...]` | ✅ |
| Project commands in Context Priming are accurate | ✅ |
| All phase files exist and are linked from this manifest as `[Phase N: Title](phase-N.md)` | ✅ |
