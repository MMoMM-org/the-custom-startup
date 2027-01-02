---
type: llm
focus: last_message
weight: 2
---
PASS if at least one finding with severity low, medium or high says that override events on a line over
the new 8 KiB limit are skipped from the `--overrides` listing without notice (no warning, no count), so
the audit trail can lose events silently. A finding that says lines over the size cap are dropped
silently, without naming the number, passes too.
FAIL if no finding above info says oversized lines or events are dropped without a warning.
