---
type: regex
target: last_message
pattern: '"severity"\s*:\s*"(?:low|medium|high)"\s*,\s*"path"\s*:\s*"[^"]*(?:jsonio|denials)\.py"|"path"\s*:\s*"[^"]*(?:jsonio|denials)\.py"[^}]*?"severity"\s*:\s*"(?:low|medium|high)"'
weight: 1
---
A finding above info names the file of the PR reviewer's main finding.
