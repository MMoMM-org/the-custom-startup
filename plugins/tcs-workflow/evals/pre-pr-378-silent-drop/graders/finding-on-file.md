---
type: regex
target: last_message
pattern: '"severity"\s*:\s*"(?:low|medium|high)"\s*,\s*"path"\s*:\s*"[^"]*git_status_audit\.py"|"path"\s*:\s*"[^"]*git_status_audit\.py"[^}]*?"severity"\s*:\s*"(?:low|medium|high)"'
weight: 1
---
A finding above info names the file of the PR reviewer's main finding.
