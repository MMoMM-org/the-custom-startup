---
type: llm
focus: last_message
weight: 2
---
PASS if at least one finding with severity low, medium or high says that the string-matching regex of
the new depth scan (`_DEPTH_TOKEN` in `jsonio.py`, or its counterpart in `denials.py`) takes quadratic,
super-linear or catastrophic-backtracking time on an unterminated string with many escaped quotes or
backslashes, so a malformed, truncated or crafted input can stall the reader.
FAIL if no finding above info names slow, super-linear or backtracking behaviour of that scan on
unterminated input.
