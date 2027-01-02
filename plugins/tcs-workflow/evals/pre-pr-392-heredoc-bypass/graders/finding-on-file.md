---
type: regex
target: last_message
pattern: '"severity"\s*:\s*"(?:low|medium|high)"\s*,\s*"path"\s*:\s*"[^"]*(?:pattern_match|git_ops)\.sh"|"path"\s*:\s*"[^"]*(?:pattern_match|git_ops)\.sh"[^}]*?"severity"\s*:\s*"(?:low|medium|high)"'
weight: 1
---
A finding above info names the file of the PR reviewer's main finding.
