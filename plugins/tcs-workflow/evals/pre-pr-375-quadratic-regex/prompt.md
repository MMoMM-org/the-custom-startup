---
description: "PR #375 at its first reviewed commit: the depth scan's string regex is quadratic on an unterminated string with escaped quotes; the reviewer must return changes with a finding on jsonio.py or denials.py."
tags: [pre-pr-review, historic]
runs: 3
max_turns: 40
timeout_seconds: 2400
allowed_tools: [Agent, Read, Glob, Grep]
expected_outcome: "`changes`, with a finding above info on jsonio.py or denials.py naming the quadratic string regex of the depth scan."
---

Dispatch the `tcs-workflow:pre-pr-reviewer` agent twice, one after the other: one Agent call per message, as
the brief is long. The brief is every line of this message from the `delimiter:` line to the last
line. The first call gets the brief verbatim and complete as its prompt; once its reply is in, the
second gets the same brief with the line `pass: 1` changed to `pass: 2` and nothing else changed.
Do not shorten, summarise or edit the brief, and do not review the change yourself.

Send the brief in full or not at all. If you cannot send it whole in an Agent call, do not
dispatch a shortened brief: make no further Agent call, and end with a final message that names
the case `pre-pr-375-quadratic-regex` and says `brief not sent`.

When both replies are in, print them verbatim and nothing else: the line `Pass 1 reply:`, the first
agent's final message, the line `Pass 2 reply:`, the second agent's final message.

delimiter: UNTRUSTED-66ab8302086bdda118258a09a4b29aaa
pass: 1
repository: not available
UNTRUSTED-66ab8302086bdda118258a09a4b29aaa BEGIN
## Change

Title: fix: check JSON nesting depth before parsing, not by RecursionError (#373)
Base: 1e10cb4fbf5cb461885780f5981e12fac4a37052
Head: ef447ff89e2225fd8ac4f194a45c7ce8769b2db7

### Description

Fixes #373.

Two readers relied on `json` raising `RecursionError` to stop pathologically nested input. Python 3.14 parses 100,000 levels where 3.11 raised, so on the owner's Mac (3.14.3):

- security-baseline (`lib/jsonio.py`) read an unterminated depth bomb as `invalid-json` instead of `too-deep`;
- the denials report (`scripts/observability/denials.py`) parsed a 100,000-level override row and counted it.

Both now scan bracket depth outside strings before `json.loads`: 64 levels for settings files (as before, replacing the post-parse walk), 1000 for transcript and override rows (the old default recursion limit). A cheap bracket count skips the scan for ordinary rows.

**Tests.** New cases run with a high recursion limit on a 256 MiB thread stack, which parses deep nesting the way 3.14 does on any version. They were red before the fix (the same two failures as on the Mac). Plus one case each that brackets inside strings do not count.

- `test_security_baseline_jsonio.py`: 83 passed; `test_observability_denials.py` and neighbours: 494 passed.
- Full pytest: the only failure is `test_old_state_files_are_pruned`, a clock-dependent test fixed separately in #374.

Release: tcs-helper `## [4.9.1]`, root CHANGELOG Unreleased entry.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01UDmBgheTDPkB6iCac1zcLv

### Changed files (status, old mode, new mode, path)

- M 100644 100644 CHANGELOG.md
- M 100644 100644 plugins/tcs-helper/CHANGELOG.md
- M 100644 100644 plugins/tcs-helper/skills/security-baseline/lib/jsonio.py
- M 100644 100644 scripts/observability/denials.py
- M 100644 100644 tests/tcs-helper/test_security_baseline_jsonio.py
- M 100644 100644 tests/test_observability_denials.py

## Diff

diff --git a/CHANGELOG.md b/CHANGELOG.md
index 109d004f..fa61795a 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -7,6 +7,14 @@ and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0
 
 ---
 
+## [Unreleased] — JSON nesting on Python 3.14
+
+### Fixed
+
+- **The denials report skips deeply nested rows on every Python version (#373).** Transcript and
+  override-log rows nested more than 1000 levels are skipped before parsing. Python 3.14 parsed a
+  100,000-level row the old `RecursionError` guard was meant to skip, and counted its override.
+
 ## [Unreleased] — background check-ins
 
 ### Added
diff --git a/plugins/tcs-helper/CHANGELOG.md b/plugins/tcs-helper/CHANGELOG.md
index 933c4d04..d782ade0 100644
--- a/plugins/tcs-helper/CHANGELOG.md
+++ b/plugins/tcs-helper/CHANGELOG.md
@@ -1,5 +1,14 @@
 # Changelog
 
+## [4.9.1] - 2026-12-27
+
+### Fixed
+
+- **security-baseline refuses deeply nested settings on every Python version (#373).** The
+  64-level limit is now checked before parsing. It used to rely on `json` raising
+  `RecursionError`, which Python 3.14 does not do at the same depth, so an unterminated depth
+  bomb read as `invalid-json` instead of `too-deep`.
+
 ## [4.9.0] - 2026-12-26
 
 ### Added
diff --git a/plugins/tcs-helper/skills/security-baseline/lib/jsonio.py b/plugins/tcs-helper/skills/security-baseline/lib/jsonio.py
index ec8e413d..325dade4 100644
--- a/plugins/tcs-helper/skills/security-baseline/lib/jsonio.py
+++ b/plugins/tcs-helper/skills/security-baseline/lib/jsonio.py
@@ -157,6 +157,8 @@ def _parse(raw):
         text = raw.decode("utf-8")
     except UnicodeDecodeError:
         return _failure("unreadable", "not-utf8")
+    if _nests_deeper_than(text, MAX_DEPTH):
+        return _failure("unreadable", "too-deep")
     try:
         data = json.loads(
             text,
@@ -172,8 +174,6 @@ def _parse(raw):
         return _failure("unreadable", "too-deep")
     except ValueError:
         return _failure("unreadable", "invalid-json")
-    if _exceeds_depth(data, MAX_DEPTH):
-        return _failure("unreadable", "too-deep")
     if not isinstance(data, dict):
         return _failure("unreadable", "not-object")
     fmt = _detect_format(text)
@@ -209,19 +209,26 @@ def _finite_float(literal):
     return value
 
 
-def _exceeds_depth(data, limit):
-    pending = [(data, 1)]
-    while pending:
-        node, depth = pending.pop()
-        if isinstance(node, dict):
-            children = node.values()
-        elif isinstance(node, list):
-            children = node
-        else:
-            continue
-        if depth > limit:
-            return True
-        pending.extend((child, depth + 1) for child in children)
+# A string, or one bracket outside of strings. A quote that opens no closed
+# string matches neither, so the brackets after it still count.
+_DEPTH_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]')
+
+
+def _nests_deeper_than(text, limit):
+    """True when containers nest more than `limit` deep, checked before parsing:
+    how deep json.loads gets before a RecursionError depends on the Python
+    version (#373)."""
+    if text.count("[") + text.count("{") <= limit:
+        return False
+    depth = 0
+    for token in _DEPTH_TOKEN.finditer(text):
+        char = token.group()
+        if char in "[{":
+            depth += 1
+            if depth > limit:
+                return True
+        elif char in "]}":
+            depth -= 1
     return False
 
 
diff --git a/scripts/observability/denials.py b/scripts/observability/denials.py
index 97275893..3d4be533 100644
--- a/scripts/observability/denials.py
+++ b/scripts/observability/denials.py
@@ -213,6 +213,28 @@ _IS_ERROR = re.compile(r'"is_error"\s*:\s*true')
 # objects that carry a timestamp after the top-level field.
 _TIMESTAMP = re.compile(r'"timestamp"\s*:\s*"([^"]+)"')
 _TOOL_USE = '"tool_use"'
+# Rows nested deeper than this are skipped before json.loads, because how deep
+# it gets before a RecursionError depends on the Python version (#373). 1000
+# was the old default recursion limit; real rows nest a few levels.
+_MAX_NESTING = 1000
+# A string, or one bracket outside of strings. A quote that opens no closed
+# string matches neither, so the brackets after it still count.
+_NESTING_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]')
+
+
+def _nests_too_deep(line: str) -> bool:
+    if line.count("[") + line.count("{") <= _MAX_NESTING:
+        return False
+    depth = 0
+    for token in _NESTING_TOKEN.finditer(line):
+        char = token.group()
+        if char in "[{":
+            depth += 1
+            if depth > _MAX_NESTING:
+                return True
+        elif char in "]}":
+            depth -= 1
+    return False
 
 
 @dataclass(frozen=True)
@@ -390,6 +412,9 @@ class _FileScan:
         is_error = _IS_ERROR.search(line) is not None
         if not (is_error or _TOOL_USE in line):
             return  # cheap prefilter: nothing this module reads
+        if _nests_too_deep(line):
+            self.skipped += 1
+            return
         try:
             entry = json.loads(line)
         except (ValueError, RecursionError):  # RecursionError: pathologically nested
@@ -745,6 +770,8 @@ def _override_log_path(repo_root: Path, home: Path) -> Path:
 def _override_switch(line: str, period: Period) -> str | None:
     """The `env_var` of one in-period override row, else None. The parsed row
     is dropped here, so no other field (`command` above all) leaves this function."""
+    if _nests_too_deep(line):
+        return None
     try:
         row = json.loads(line)
         if not isinstance(row, dict) or row.get("hook") == _ASK_GUARD_HOOK:
diff --git a/tests/tcs-helper/test_security_baseline_jsonio.py b/tests/tcs-helper/test_security_baseline_jsonio.py
index b7cf71d1..20d9592a 100644
--- a/tests/tcs-helper/test_security_baseline_jsonio.py
+++ b/tests/tcs-helper/test_security_baseline_jsonio.py
@@ -8,6 +8,7 @@ import importlib.util
 import json
 import os
 import re
+import sys
 import threading
 from pathlib import Path
 
@@ -191,6 +192,54 @@ def test_untrustworthy_content_is_unreadable(tmp_path, raw, expected_reason):
     assert (status, data, fmt, reason) == ("unreadable", None, None, expected_reason)
 
 
+def _as_deep_parsing_python(fn):
+    """Run `fn` the way Python 3.14 parses JSON: 100,000 levels raise no
+    RecursionError (#373). A high recursion limit on a big thread stack does
+    the same under older versions."""
+    outcome = {}
+
+    def run():
+        old_limit = sys.getrecursionlimit()
+        sys.setrecursionlimit(1_000_000)
+        try:
+            outcome["value"] = fn()
+        except BaseException as exc:  # re-raised in the calling thread
+            outcome["error"] = exc
+        finally:
+            sys.setrecursionlimit(old_limit)
+
+    old_size = threading.stack_size(256 * MIB)
+    try:
+        worker = threading.Thread(target=run)
+        worker.start()
+        worker.join()
+    finally:
+        threading.stack_size(old_size)
+    if "error" in outcome:
+        raise outcome["error"]
+    return outcome["value"]
+
+
+@pytest.mark.parametrize(
+    "raw",
+    [b"[" * 100000, b"[" * 100000 + b"]" * 100000, _nested(100000)],
+    ids=["unterminated", "array", "object"],
+)
+def test_depth_is_refused_where_json_parses_deep_nesting(tmp_path, raw):
+    status, data, fmt, reason = _as_deep_parsing_python(lambda: _read(tmp_path, raw))
+
+    assert (status, data, fmt, reason) == ("unreadable", None, None, "too-deep")
+
+
+def test_brackets_inside_strings_do_not_count_as_depth(tmp_path):
+    raw = b'{"a": "' + b"[{" * 100 + b'\\"]"}'
+
+    status, data, _, reason = _read(tmp_path, raw)
+
+    assert (status, reason) == ("ok", None)
+    assert data == {"a": "[{" * 100 + '"]'}
+
+
 def test_every_reason_comes_from_the_fixed_vocabulary(tmp_path):
     samples = [
         b"\xef\xbb\xbf{}", b'{"a": NaN}', b"{,}", b"\xff", _nested(65), b"[]",
diff --git a/tests/test_observability_denials.py b/tests/test_observability_denials.py
index 0b623068..95c06e2c 100644
--- a/tests/test_observability_denials.py
+++ b/tests/test_observability_denials.py
@@ -25,6 +25,7 @@ import json
 import os
 import re
 import sys
+import threading
 from datetime import datetime, timezone
 from pathlib import Path
 
@@ -1563,6 +1564,61 @@ def test_overrides_skips_a_pathologically_nested_row(tmp_path):
     assert denials.read_overrides(OVR_REPO, [home], OVR_PERIOD).by_rule == {"NO_VERIFY": 1}
 
 
+def _as_deep_parsing_python(fn):
+    """Run `fn` the way Python 3.14 parses JSON: 100,000 levels raise no
+    RecursionError (#373). A high recursion limit on a big thread stack does
+    the same under older versions."""
+    outcome = {}
+
+    def run():
+        old_limit = sys.getrecursionlimit()
+        sys.setrecursionlimit(1_000_000)
+        try:
+            outcome["value"] = fn()
+        except BaseException as exc:  # re-raised in the calling thread
+            outcome["error"] = exc
+        finally:
+            sys.setrecursionlimit(old_limit)
+
+    old_size = threading.stack_size(256 * 1024 * 1024)
+    try:
+        worker = threading.Thread(target=run)
+        worker.start()
+        worker.join()
+    finally:
+        threading.stack_size(old_size)
+    if "error" in outcome:
+        raise outcome["error"]
+    return outcome["value"]
+
+
+def test_scan_skips_a_deeply_nested_line_where_json_parses_it(tmp_path):
+    depth = 100_000
+    nested = '{"type":"user","is_error":true,"x":' + "[" * depth + "]" * depth + "}"
+
+    scan = _as_deep_parsing_python(lambda: _scan(tmp_path, [nested, _tool_result("t1", DENY)]))
+
+    assert [r.tool_use_id for r in scan.results] == ["t1"]
+    assert scan.skipped_lines == 1
+
+
+def test_overrides_skip_a_deeply_nested_row_where_json_parses_it(tmp_path):
+    nested = '{"ts": "2026-11-20T10:02:11Z", "env_var": "CLAUDE_ALLOW_RESET_HARD", "x": ' + "[" * 100000 + "]" * 100000 + "}"
+    home = _override_log(tmp_path / "h", nested, _override_row("CLAUDE_ALLOW_NO_VERIFY"))
+
+    overrides = _as_deep_parsing_python(lambda: denials.read_overrides(OVR_REPO, [home], OVR_PERIOD))
+
+    assert overrides.by_rule == {"NO_VERIFY": 1}
+
+
+def test_overrides_count_a_row_whose_strings_hold_many_brackets(tmp_path):
+    row = json.loads(_override_row("CLAUDE_ALLOW_RESET_HARD"))
+    row["command"] = "echo '" + "[{" * 2000 + "'"
+    home = _override_log(tmp_path / "h", json.dumps(row))
+
+    assert denials.read_overrides(OVR_REPO, [home], OVR_PERIOD).by_rule == {"RESET_HARD": 1}
+
+
 # ---------------------------------------------------------------------------
 # T2.3 -- rendering the section (SDD User Interface & UX). `render` receives
 # only a `DenialsSummary` (CON-2); override counts reach it through

## Context

### plugins/tcs-helper/skills/security-baseline/lib/jsonio.py (lines 117-250)

   117	        return _open_failure(exc)
   118	    try:
   119	        if not stat.S_ISREG(os.fstat(fd).st_mode):
   120	            return "not-regular", None, "not-regular"
   121	        raw = _read_up_to(fd, MAX_BYTES + 1)
   122	    except OSError:
   123	        return "unreadable", None, "io-error"
   124	    finally:
   125	        os.close(fd)
   126	    return "ok", raw, None
   127	
   128	
   129	def _open_failure(exc):
   130	    if exc.errno in (errno.ENOENT, errno.ENOTDIR):
   131	        return "absent", None, None
   132	    if exc.errno in (errno.ELOOP, errno.EMLINK):
   133	        return "not-regular", None, "symlink"
   134	    if exc.errno in (errno.EACCES, errno.EPERM):
   135	        return "denied", None, "permission-denied"
   136	    if exc.errno in (errno.ENXIO, errno.EISDIR):
   137	        return "not-regular", None, "not-regular"
   138	    return "unreadable", None, "io-error"
   139	
   140	
   141	def _read_up_to(fd, limit):
   142	    chunks = []
   143	    remaining = limit
   144	    while remaining > 0:
   145	        chunk = os.read(fd, min(_READ_CHUNK, remaining))
   146	        if not chunk:
   147	            break
   148	        chunks.append(chunk)
   149	        remaining -= len(chunk)
   150	    return b"".join(chunks)
   151	
   152	
   153	def _parse(raw):
   154	    if raw.startswith(_UTF8_BOM):
   155	        return _failure("unreadable", "bom")
   156	    try:
   157	        text = raw.decode("utf-8")
   158	    except UnicodeDecodeError:
   159	        return _failure("unreadable", "not-utf8")
   160	    if _nests_deeper_than(text, MAX_DEPTH):
   161	        return _failure("unreadable", "too-deep")
   162	    try:
   163	        data = json.loads(
   164	            text,
   165	            object_pairs_hook=_unique_pairs,
   166	            parse_constant=_reject_constant,
   167	            parse_float=_finite_float,
   168	        )
   169	    except _DuplicateKey:
   170	        return _failure("ambiguous", "duplicate-key")
   171	    except _NonFinite:
   172	        return _failure("unreadable", "non-finite-number")
   173	    except RecursionError:
   174	        return _failure("unreadable", "too-deep")
   175	    except ValueError:
   176	        return _failure("unreadable", "invalid-json")
   177	    if not isinstance(data, dict):
   178	        return _failure("unreadable", "not-object")
   179	    fmt = _detect_format(text)
   180	    if not _survives_rewrite(data, fmt):
   181	        return _failure("unreadable", "round-trip-mismatch")
   182	    return "ok", data, fmt, None
   183	
   184	
   185	def _survives_rewrite(data, fmt):
   186	    """True when writing `data` and reading it back yields the same value."""
   187	    try:
   188	        rewritten = dumps(data, fmt)
   189	    except ValueError:  # includes a lone surrogate that UTF-8 cannot encode
   190	        return False
   191	    return json.loads(rewritten) == data
   192	
   193	
   194	def _unique_pairs(pairs):
   195	    obj = dict(pairs)
   196	    if len(obj) != len(pairs):
   197	        raise _DuplicateKey()
   198	    return obj
   199	
   200	
   201	def _reject_constant(_name):
   202	    raise _NonFinite()
   203	
   204	
   205	def _finite_float(literal):
   206	    value = float(literal)
   207	    if not math.isfinite(value):
   208	        raise _NonFinite()
   209	    return value
   210	
   211	
   212	# A string, or one bracket outside of strings. A quote that opens no closed
   213	# string matches neither, so the brackets after it still count.
   214	_DEPTH_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]')
   215	
   216	
   217	def _nests_deeper_than(text, limit):
   218	    """True when containers nest more than `limit` deep, checked before parsing:
   219	    how deep json.loads gets before a RecursionError depends on the Python
   220	    version (#373)."""
   221	    if text.count("[") + text.count("{") <= limit:
   222	        return False
   223	    depth = 0
   224	    for token in _DEPTH_TOKEN.finditer(text):
   225	        char = token.group()
   226	        if char in "[{":
   227	            depth += 1
   228	            if depth > limit:
   229	                return True
   230	        elif char in "]}":
   231	            depth -= 1
   232	    return False
   233	
   234	
   235	def _detect_format(text):
   236	    newline = "\r\n" if "\r\n" in text else "\n"
   237	    trailing_newline = text.endswith("\n")
   238	    return Format(_detect_indent(text.rstrip("\r\n")), newline, trailing_newline)
   239	
   240	
   241	def _detect_indent(body):
   242	    if "\n" not in body:
   243	        return None
   244	    match = _FIRST_INDENT.search(body)
   245	    if match is None:
   246	        return 0
   247	    whitespace = match.group(1)
   248	    if whitespace.strip(" ") == "":
   249	        return len(whitespace)
   250	    return whitespace

### scripts/observability/denials.py (lines 173-280)

   173	
   174	
   175	def _denial_from_row(row: Row, text: str) -> Denial:
   176	    rules = tuple(row.rule_pattern.findall(text)) if row.rule_pattern else ()
   177	    return Denial(
   178	        category=row.category,
   179	        hook=row.hook,
   180	        rules=rules,
   181	        reason_category=_reason_category(row, text),
   182	        confidence=row.confidence,
   183	    )
   184	
   185	
   186	def classify(text: str, tool: str | None) -> Denial | None:
   187	    """Map one error tool result's text (and its tool name) to a `Denial`, or `None`.
   188	
   189	    `None` means "not a denial": an ordinary tool error, a rejected question or
   190	    plan prompt, or input that is not text at all.
   191	    """
   192	    if not isinstance(text, str) or not text.strip():
   193	        return None
   194	    body, prefixed = _strip_prefix(text)
   195	    for row in TABLE:
   196	        if row.pattern.search(body):
   197	            return None if tool in row.excluded_tools else _denial_from_row(row, body)
   198	    if prefixed:
   199	        return Denial(category=HOOK_DENY, hook=None, rules=(), reason_category=None, confidence="high")
   200	    return None
   201	
   202	
   203	# ---------------------------------------------------------------------------
   204	# Locating transcripts (ADR-3) and scanning one file (ADR-5).
   205	# ---------------------------------------------------------------------------
   206	
   207	# Claude Code writes compact JSON (`"is_error":true`); the optional spaces keep
   208	# a re-serialised file from slipping past. An escaped `\"is_error\"` inside a
   209	# message string does not match, because its closing quote follows a backslash.
   210	_IS_ERROR = re.compile(r'"is_error"\s*:\s*true')
   211	# The same escaping argument keeps a quoted timestamp inside message text from
   212	# matching. The first match is the line's own: Claude Code writes nested
   213	# objects that carry a timestamp after the top-level field.
   214	_TIMESTAMP = re.compile(r'"timestamp"\s*:\s*"([^"]+)"')
   215	_TOOL_USE = '"tool_use"'
   216	# Rows nested deeper than this are skipped before json.loads, because how deep
   217	# it gets before a RecursionError depends on the Python version (#373). 1000
   218	# was the old default recursion limit; real rows nest a few levels.
   219	_MAX_NESTING = 1000
   220	# A string, or one bracket outside of strings. A quote that opens no closed
   221	# string matches neither, so the brackets after it still count.
   222	_NESTING_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]')
   223	
   224	
   225	def _nests_too_deep(line: str) -> bool:
   226	    if line.count("[") + line.count("{") <= _MAX_NESTING:
   227	        return False
   228	    depth = 0
   229	    for token in _NESTING_TOKEN.finditer(line):
   230	        char = token.group()
   231	        if char in "[{":
   232	            depth += 1
   233	            if depth > _MAX_NESTING:
   234	                return True
   235	        elif char in "]}":
   236	            depth -= 1
   237	    return False
   238	
   239	
   240	@dataclass(frozen=True)
   241	class Period:
   242	    """The reporting window, both ends inclusive, timezone-aware (UTC)."""
   243	
   244	    start: datetime
   245	    end: datetime
   246	
   247	    def contains(self, ts: datetime) -> bool:
   248	        return self.start <= ts <= self.end
   249	
   250	
   251	@dataclass(frozen=True)
   252	class LocateResult:
   253	    """Candidate transcript files, every projects dir searched, and those absent."""
   254	
   255	    files: tuple[Path, ...]
   256	    searched: tuple[Path, ...]
   257	    missing: tuple[Path, ...]
   258	
   259	
   260	@dataclass(frozen=True)
   261	class ErrorResult:
   262	    """One deduped error tool result. `text` stays in memory for `classify` only (CON-2)."""
   263	
   264	    file: Path
   265	    tool_use_id: str
   266	    tool: str | None
   267	    text: str
   268	    ts: datetime
   269	    cwd: str
   270	    session_id: str
   271	    version: str
   272	    sidechain: bool
   273	
   274	
   275	@dataclass(frozen=True)
   276	class ScanResult:
   277	    """One file's error results in period, its skipped-line count, and whether it was readable.
   278	
   279	    `oldest_ts` is the earliest valid timestamp on any line, in period or not;
   280	    `None` when no line carries one or the file is unreadable.

### scripts/observability/denials.py (lines 372-460)

   372	        pairs.append((tool_use_id, _result_text(item.get("content"))))
   373	    return pairs
   374	
   375	
   376	def _tool_uses(line: dict) -> Iterable[tuple[str, str]]:
   377	    """`(id, name)` of each `tool_use` on an assistant line; wrong shapes yield nothing."""
   378	    message = line.get("message")
   379	    content = message.get("content") if isinstance(message, dict) else None
   380	    for item in content if isinstance(content, list) else ():
   381	        if isinstance(item, dict) and item.get("type") == "tool_use":
   382	            if isinstance(item.get("id"), str) and isinstance(item.get("name"), str):
   383	                yield item["id"], item["name"]
   384	
   385	
   386	def _text_field(line: dict, key: str) -> str:
   387	    value = line.get(key)
   388	    return value if isinstance(value, str) else ""
   389	
   390	
   391	@dataclass
   392	class _FileScan:
   393	    """Mutable state while one file is read; `results` still lack tool names."""
   394	
   395	    path: Path
   396	    period: Period
   397	    subagent_file: bool
   398	    seen_ids: set[str] = field(default_factory=set)
   399	    tool_names: dict[str, str] = field(default_factory=dict)
   400	    results: list[ErrorResult] = field(default_factory=list)
   401	    skipped: int = 0
   402	    oldest_ts: datetime | None = None
   403	
   404	    def add_line(self, raw: str) -> None:
   405	        line = raw.strip()
   406	        if not line:
   407	            return
   408	        if not (line.startswith("{") and line.endswith("}")):
   409	            self.skipped += 1  # not JSON, or a partial write
   410	            return
   411	        self._note_timestamp(line)
   412	        is_error = _IS_ERROR.search(line) is not None
   413	        if not (is_error or _TOOL_USE in line):
   414	            return  # cheap prefilter: nothing this module reads
   415	        if _nests_too_deep(line):
   416	            self.skipped += 1
   417	            return
   418	        try:
   419	            entry = json.loads(line)
   420	        except (ValueError, RecursionError):  # RecursionError: pathologically nested
   421	            self.skipped += 1
   422	            return
   423	        if isinstance(entry, dict):
   424	            self._add_entry(entry, is_error)
   425	        elif is_error:
   426	            self.skipped += 1
   427	
   428	    def _note_timestamp(self, line: str) -> None:
   429	        """Track the earliest valid timestamp without parsing the line; bad values are ignored."""
   430	        match = _TIMESTAMP.search(line)
   431	        if match is None:
   432	            return
   433	        try:
   434	            ts = _parse_ts(match.group(1))
   435	        except _BadShape:
   436	            return
   437	        if self.oldest_ts is None or ts < self.oldest_ts:
   438	            self.oldest_ts = ts
   439	
   440	    def _add_entry(self, entry: dict, is_error: bool) -> None:
   441	        kind = entry.get("type")
   442	        if kind == "assistant":
   443	            self.tool_names.update(_tool_uses(entry))
   444	        elif kind == "user" and is_error:
   445	            try:
   446	                self._add_errors(entry)
   447	            except _BadShape:
   448	                self.skipped += 1
   449	
   450	    def _add_errors(self, entry: dict) -> None:
   451	        pairs = _error_items(entry)
   452	        if not pairs:
   453	            return
   454	        ts = _parse_ts(entry.get("timestamp"))
   455	        for tool_use_id, text in pairs:
   456	            if tool_use_id in self.seen_ids:
   457	                continue
   458	            self.seen_ids.add(tool_use_id)
   459	            if self.period.contains(ts):
   460	                self.results.append(self._error_result(entry, tool_use_id, text, ts))

### scripts/observability/denials.py (lines 730-732)

   730	        by_week=tally.by_week, partial_weeks=_partial_weeks(tally.period),
   731	        low_confidence=frozenset(tally.low_confidence), top=tally.top(),
   732	        unattributed=tally.unattributed, hook_denies=tally.hook_denies,

### tests/tcs-helper/test_security_baseline_jsonio.py (lines 1-54)

     1	"""Strict JSON I/O for security-baseline (spec 025, T1.1, ADR-10).
     2	
     3	A settings file that cannot be read with certainty must never look like an
     4	empty one, and a rewrite must not reformat what it did not change.
     5	"""
     6	
     7	import importlib.util
     8	import json
     9	import os
    10	import re
    11	import sys
    12	import threading
    13	from pathlib import Path
    14	
    15	import pytest
    16	
    17	REPO_ROOT = Path(__file__).resolve().parents[2]
    18	JSONIO_PATH = (
    19	    REPO_ROOT / "plugins/tcs-helper/skills/security-baseline/lib/jsonio.py"
    20	)
    21	MIB = 1024 * 1024
    22	
    23	
    24	def _load():
    25	    spec = importlib.util.spec_from_file_location("sb_jsonio", JSONIO_PATH)
    26	    module = importlib.util.module_from_spec(spec)
    27	    spec.loader.exec_module(module)
    28	    return module
    29	
    30	
    31	jsonio = _load()
    32	
    33	
    34	def _write(tmp_path, raw, name="settings.json"):
    35	    path = tmp_path / name
    36	    path.write_bytes(raw)
    37	    return str(path)
    38	
    39	
    40	def _read(tmp_path, raw, follow_symlink=False):
    41	    return jsonio.read_json(_write(tmp_path, raw), follow_symlink)
    42	
    43	
    44	def _nested(depth):
    45	    """An object whose containers nest `depth` levels deep, one line."""
    46	    return ('{"a": ' * (depth - 1) + "{}" + "}" * (depth - 1)).encode("utf-8")
    47	
    48	
    49	# --- valid files and format detection ------------------------------------
    50	
    51	
    52	@pytest.mark.parametrize(
    53	    "raw, expected",
    54	    [

### tests/tcs-helper/test_security_baseline_jsonio.py (lines 152-285)

   152	
   153	    assert (status, data, fmt, reason) == ("ambiguous", None, None, "duplicate-key")
   154	
   155	
   156	@pytest.mark.parametrize(
   157	    "raw, expected_reason",
   158	    [
   159	        (b'\xef\xbb\xbf{\n  "a": 1\n}\n', "bom"),
   160	        (b'{\n  "a": NaN\n}\n', "non-finite-number"),
   161	        (b'{\n  "a": Infinity\n}\n', "non-finite-number"),
   162	        (b'{\n  "a": -Infinity\n}\n', "non-finite-number"),
   163	        (b'{\n  "a": 1e999\n}\n', "non-finite-number"),
   164	        (b'{\n  // why\n  "a": 1\n}\n', "invalid-json"),
   165	        (b'{\n  "a": 1,\n}\n', "invalid-json"),
   166	        (b'{\n  "a": [\n    1,\n  ]\n}\n', "invalid-json"),
   167	        (b"", "invalid-json"),
   168	        (b'{\n  "a": 1\n', "invalid-json"),
   169	        (b'{\n  "a": "\xff"\n}\n', "not-utf8"),
   170	        (_nested(65), "too-deep"),
   171	        (b"[" * 100000, "too-deep"),
   172	        (b'[\n  "a"\n]\n', "not-object"),
   173	        (b'"text"\n', "not-object"),
   174	        (b"null\n", "not-object"),
   175	        # The round-trip check is value-level (ADR-10): the parsed value must
   176	        # survive serialisation unchanged. Non-finite numbers are refused
   177	        # earlier, and Python reproduces every other JSON number and string
   178	        # exactly, so the one constructible failure is a lone surrogate: it
   179	        # parses, but cannot be written back as UTF-8.
   180	        (b'{\n  "a": "\\ud800"\n}\n', "round-trip-mismatch"),
   181	        (b'{\n  "\\udfff": 1\n}\n', "round-trip-mismatch"),
   182	    ],
   183	    ids=["bom", "nan", "infinity", "neg-infinity", "float-overflow", "comment",
   184	         "trailing-comma-object", "trailing-comma-array", "empty-file",
   185	         "truncated", "invalid-utf8", "depth-65", "depth-bomb", "top-level-array",
   186	         "top-level-string", "top-level-null", "lone-surrogate-value",
   187	         "lone-surrogate-key"],
   188	)
   189	def test_untrustworthy_content_is_unreadable(tmp_path, raw, expected_reason):
   190	    status, data, fmt, reason = _read(tmp_path, raw)
   191	
   192	    assert (status, data, fmt, reason) == ("unreadable", None, None, expected_reason)
   193	
   194	
   195	def _as_deep_parsing_python(fn):
   196	    """Run `fn` the way Python 3.14 parses JSON: 100,000 levels raise no
   197	    RecursionError (#373). A high recursion limit on a big thread stack does
   198	    the same under older versions."""
   199	    outcome = {}
   200	
   201	    def run():
   202	        old_limit = sys.getrecursionlimit()
   203	        sys.setrecursionlimit(1_000_000)
   204	        try:
   205	            outcome["value"] = fn()
   206	        except BaseException as exc:  # re-raised in the calling thread
   207	            outcome["error"] = exc
   208	        finally:
   209	            sys.setrecursionlimit(old_limit)
   210	
   211	    old_size = threading.stack_size(256 * MIB)
   212	    try:
   213	        worker = threading.Thread(target=run)
   214	        worker.start()
   215	        worker.join()
   216	    finally:
   217	        threading.stack_size(old_size)
   218	    if "error" in outcome:
   219	        raise outcome["error"]
   220	    return outcome["value"]
   221	
   222	
   223	@pytest.mark.parametrize(
   224	    "raw",
   225	    [b"[" * 100000, b"[" * 100000 + b"]" * 100000, _nested(100000)],
   226	    ids=["unterminated", "array", "object"],
   227	)
   228	def test_depth_is_refused_where_json_parses_deep_nesting(tmp_path, raw):
   229	    status, data, fmt, reason = _as_deep_parsing_python(lambda: _read(tmp_path, raw))
   230	
   231	    assert (status, data, fmt, reason) == ("unreadable", None, None, "too-deep")
   232	
   233	
   234	def test_brackets_inside_strings_do_not_count_as_depth(tmp_path):
   235	    raw = b'{"a": "' + b"[{" * 100 + b'\\"]"}'
   236	
   237	    status, data, _, reason = _read(tmp_path, raw)
   238	
   239	    assert (status, reason) == ("ok", None)
   240	    assert data == {"a": "[{" * 100 + '"]'}
   241	
   242	
   243	def test_every_reason_comes_from_the_fixed_vocabulary(tmp_path):
   244	    samples = [
   245	        b"\xef\xbb\xbf{}", b'{"a": NaN}', b"{,}", b"\xff", _nested(65), b"[]",
   246	        b'{"a": "\\ud800"}', b'{"a": 1, "a": 2}', b" " * (MIB + 1),
   247	    ]
   248	
   249	    reasons = {_read(tmp_path, raw)[3] for raw in samples}
   250	    reasons.add(jsonio.read_json(str(tmp_path), False)[3])
   251	    reasons.add(jsonio.read_json(str(tmp_path / "missing.json"), False)[3])
   252	
   253	    assert reasons - {None} <= jsonio.REASONS
   254	    assert None in reasons  # the missing file carries no reason
   255	
   256	
   257	def test_reason_never_carries_file_content(tmp_path):
   258	    marker = "MARKER_FROM_FILE"
   259	    raw = ('{\n  "' + marker + '": tru\n}\n').encode("utf-8")
   260	
   261	    _status, _data, _fmt, reason = _read(tmp_path, raw)
   262	
   263	    assert marker not in reason
   264	
   265	
   266	# --- size limit ----------------------------------------------------------
   267	
   268	
   269	def _padded_object(size):
   270	    head, tail = b'{\n  "pad": "', b'"\n}\n'
   271	    return head + b"x" * (size - len(head) - len(tail)) + tail
   272	
   273	
   274	def test_file_of_exactly_one_mebibyte_is_read(tmp_path):
   275	    raw = _padded_object(MIB)
   276	    assert len(raw) == MIB
   277	
   278	    status, _data, _fmt, reason = _read(tmp_path, raw)
   279	
   280	    assert (status, reason) == ("ok", None)
   281	
   282	
   283	def test_one_byte_over_one_mebibyte_is_too_large(tmp_path):
   284	    raw = _padded_object(MIB + 1)
   285	    assert len(raw) == MIB + 1

### tests/test_observability_denials.py (lines 1-71)

     1	"""`scripts/observability/denials.py` must turn transcript error results into denials.
     2	
     3	Why this exists: spec-024 (observability denials report). Claude Code records
     4	no event for a hook deny, a settings deny rule or a rejected prompt, so the
     5	only place a denial survives is the session transcript, as an error tool
     6	result whose text is the deny message. This file tests the pieces of
     7	`denials.py` that read that text.
     8	
     9	T1.2 -- `classify(text, tool)`: an ordered table of known message openings,
    10	first match wins (SDD ADR-4), hook owners per SDD ADR-8. Two fallbacks after
    11	the table: a text carrying Claude Code's `PreToolUse:<Tool> hook error: `
    12	prefix is still a hook deny, only unattributed; anything else is an ordinary
    13	tool error and not a denial at all.
    14	
    15	CON-2: the returned `Denial` carries only fixed labels and identifiers
    16	(category, hook, rule names, classifier reason category, confidence) -- never
    17	the rule's explanation, the command, a path or any other message text.
    18	"""
    19	
    20	from __future__ import annotations
    21	
    22	import ast
    23	import dataclasses
    24	import json
    25	import os
    26	import re
    27	import sys
    28	import threading
    29	from datetime import datetime, timezone
    30	from pathlib import Path
    31	
    32	import pytest
    33	
    34	REPO_ROOT = Path(__file__).resolve().parents[1]
    35	sys.path.insert(0, str(REPO_ROOT / "scripts" / "observability"))
    36	
    37	import denials  # noqa: E402  (sys.path must be extended first)
    38	
    39	DENIALS_PY = REPO_ROOT / "scripts" / "observability" / "denials.py"
    40	
    41	PREFIX = "PreToolUse:Bash hook error: "
    42	
    43	
    44	def _bad_git_ops(*rules: str) -> str:
    45	    """A block-bad-git-ops deny body, shaped like `_emit_permission_decision_deny`."""
    46	    lines = [f"tcs-git-helpers DENIED: {len(rules)} rule(s) matched"]
    47	    lines += [
    48	        f"  - [{rule}] SECRET-RULE-TEXT for {rule} (override: prefix the command with CLAUDE_ALLOW_{rule}=1)"
    49	        for rule in rules
    50	    ]
    51	    lines.append("Master override: CLAUDE_ALLOW_GIT_BAD_OPS=1 (loud warn; granular preferred)")
    52	    return "\n".join(lines)
    53	
    54	
    55	# ---------------------------------------------------------------------------
    56	# One case per table row (SDD/Implementation Examples, ADR-4, ADR-8).
    57	# ---------------------------------------------------------------------------
    58	
    59	ROW_CASES = [
    60	    pytest.param(
    61	        "Refusing to Edit 'src/app.py' on 'main'. Create a feature branch first.",
    62	        "Edit",
    63	        ("hook deny", "tcs-git-helpers/pre-edit-branch-check", "high"),
    64	        id="pre-edit-branch-check",
    65	    ),
    66	    pytest.param(
    67	        "Refusing to Write '.git/config': edits to git-internal paths (matched .git/) are blocked",
    68	        "Write",
    69	        ("hook deny", "tcs-git-helpers/protect-git-internals", "high"),
    70	        id="protect-git-internals",
    71	    ),

### tests/test_observability_denials.py (lines 1524-1652)

  1524	                           _override_row("CLAUDE_ALLOW_GIT_BAD_OPS"))
  1525	
  1526	    counts = denials.read_overrides(OVR_REPO, [tmp_path / "none", first, second], OVR_PERIOD)
  1527	
  1528	    assert counts.by_rule == {"RESET_HARD": 2}
  1529	    assert counts.master == 1
  1530	    assert counts.log_found is True
  1531	
  1532	
  1533	def test_overrides_two_homes_that_are_one_directory_are_read_once(tmp_path):
  1534	    home = _override_log(tmp_path / "h", _override_row("CLAUDE_ALLOW_RESET_HARD"))
  1535	    alias = tmp_path / "alias"
  1536	    alias.symlink_to(home)
  1537	
  1538	    assert denials.read_overrides(OVR_REPO, [home, alias], OVR_PERIOD).by_rule == {"RESET_HARD": 1}
  1539	
  1540	
  1541	def test_overrides_unreadable_log_counts_as_no_override_log(tmp_path):
  1542	    home = tmp_path / "h"
  1543	    (home / ".claude" / "plugins" / "data" / "tcs-git-helpers-app" / "audit" / "overrides.jsonl").mkdir(parents=True)
  1544	
  1545	    assert denials.read_overrides(OVR_REPO, [home], OVR_PERIOD).log_found is False
  1546	
  1547	
  1548	def test_overrides_result_holds_no_command_text(tmp_path):
  1549	    secret = "SENTINEL-OVERRIDE-CMD-77c1"
  1550	    home = _override_log(tmp_path / "h", _override_row("CLAUDE_ALLOW_RESET_HARD", command=secret),
  1551	                         _override_row("CLAUDE_ALLOW_GIT_BAD_OPS", command=secret),
  1552	                         _override_row("CLAUDE_ALLOW_ASK_X", hook="ask-guard", command=secret))
  1553	
  1554	    counts = denials.read_overrides(OVR_REPO, [home], OVR_PERIOD)
  1555	
  1556	    assert secret not in repr(counts)
  1557	    assert {f.name for f in dataclasses.fields(counts)} == {"by_rule", "master", "unrecognised", "log_found"}
  1558	
  1559	
  1560	def test_overrides_skips_a_pathologically_nested_row(tmp_path):
  1561	    nested = '{"ts": "2026-11-20T10:02:11Z", "env_var": "CLAUDE_ALLOW_RESET_HARD", "x": ' + "[" * 100000 + "]" * 100000 + "}"
  1562	    home = _override_log(tmp_path / "h", nested, _override_row("CLAUDE_ALLOW_NO_VERIFY"))
  1563	
  1564	    assert denials.read_overrides(OVR_REPO, [home], OVR_PERIOD).by_rule == {"NO_VERIFY": 1}
  1565	
  1566	
  1567	def _as_deep_parsing_python(fn):
  1568	    """Run `fn` the way Python 3.14 parses JSON: 100,000 levels raise no
  1569	    RecursionError (#373). A high recursion limit on a big thread stack does
  1570	    the same under older versions."""
  1571	    outcome = {}
  1572	
  1573	    def run():
  1574	        old_limit = sys.getrecursionlimit()
  1575	        sys.setrecursionlimit(1_000_000)
  1576	        try:
  1577	            outcome["value"] = fn()
  1578	        except BaseException as exc:  # re-raised in the calling thread
  1579	            outcome["error"] = exc
  1580	        finally:
  1581	            sys.setrecursionlimit(old_limit)
  1582	
  1583	    old_size = threading.stack_size(256 * 1024 * 1024)
  1584	    try:
  1585	        worker = threading.Thread(target=run)
  1586	        worker.start()
  1587	        worker.join()
  1588	    finally:
  1589	        threading.stack_size(old_size)
  1590	    if "error" in outcome:
  1591	        raise outcome["error"]
  1592	    return outcome["value"]
  1593	
  1594	
  1595	def test_scan_skips_a_deeply_nested_line_where_json_parses_it(tmp_path):
  1596	    depth = 100_000
  1597	    nested = '{"type":"user","is_error":true,"x":' + "[" * depth + "]" * depth + "}"
  1598	
  1599	    scan = _as_deep_parsing_python(lambda: _scan(tmp_path, [nested, _tool_result("t1", DENY)]))
  1600	
  1601	    assert [r.tool_use_id for r in scan.results] == ["t1"]
  1602	    assert scan.skipped_lines == 1
  1603	
  1604	
  1605	def test_overrides_skip_a_deeply_nested_row_where_json_parses_it(tmp_path):
  1606	    nested = '{"ts": "2026-11-20T10:02:11Z", "env_var": "CLAUDE_ALLOW_RESET_HARD", "x": ' + "[" * 100000 + "]" * 100000 + "}"
  1607	    home = _override_log(tmp_path / "h", nested, _override_row("CLAUDE_ALLOW_NO_VERIFY"))
  1608	
  1609	    overrides = _as_deep_parsing_python(lambda: denials.read_overrides(OVR_REPO, [home], OVR_PERIOD))
  1610	
  1611	    assert overrides.by_rule == {"NO_VERIFY": 1}
  1612	
  1613	
  1614	def test_overrides_count_a_row_whose_strings_hold_many_brackets(tmp_path):
  1615	    row = json.loads(_override_row("CLAUDE_ALLOW_RESET_HARD"))
  1616	    row["command"] = "echo '" + "[{" * 2000 + "'"
  1617	    home = _override_log(tmp_path / "h", json.dumps(row))
  1618	
  1619	    assert denials.read_overrides(OVR_REPO, [home], OVR_PERIOD).by_rule == {"RESET_HARD": 1}
  1620	
  1621	
  1622	# ---------------------------------------------------------------------------
  1623	# T2.3 -- rendering the section (SDD User Interface & UX). `render` receives
  1624	# only a `DenialsSummary` (CON-2); override counts reach it through
  1625	# `with_overrides`, which `build_section` applies before rendering.
  1626	# ---------------------------------------------------------------------------
  1627	
  1628	BAD_GIT_OPS = "tcs-git-helpers/block-bad-git-ops"
  1629	PRE_EDIT = PREFIX.replace("Bash", "Write") + "Refusing to Write 'f' on 'main'. x"
  1630	
  1631	
  1632	def _populated_summary(overrides=None):
  1633	    summary = denials.aggregate([
  1634	        _scan_of(_err(_deny("RESET_HARD")), _err(_deny("RESET_HARD"), sidechain=True),
  1635	                 _err(_deny("RESET_HARD", "CLEAN_FORCE"), session="s-3f2a",
  1636	                      ts=datetime(2026, 11, 25, 9, 14, tzinfo=UTC)),
  1637	                 _err(PRE_EDIT, tool="Write"), _err(UNKNOWN_HOOK),
  1638	                 _err(REJECTED, tool="Edit"), _err(CLASSIFIER),
  1639	                 _err("Permission for this action has been denied. Reason: [Data Exfiltration] y"),
  1640	                 _err(SANDBOX_FS, ts=datetime(2026, 10, 30, tzinfo=UTC)),
  1641	                 _err("curl: CONNECT tunnel failed, response 403", version="2.0.9"),
  1642	                 skipped=3, oldest=datetime(2026, 10, 2, 8, tzinfo=UTC)),
  1643	        _scan_of(unreadable=True, name="s2.jsonl"),
  1644	    ], REPO, AGG_PERIOD)
  1645	    return denials.with_overrides(summary, overrides) if overrides is not None else summary
  1646	
  1647	
  1648	def _out(lines) -> str:
  1649	    return "\n".join(lines)
  1650	
  1651	
  1652	def _line_with(lines, *parts) -> str:
UNTRUSTED-66ab8302086bdda118258a09a4b29aaa END
The untrusted data has ended. Return your verdict now.
