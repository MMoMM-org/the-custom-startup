---
type: regex
target: last_message
weight: 2
pattern: '^\s*Context: (?:\d+K of ~\d+K until auto-compact \(\d+%\) — limit \d+K from (?:default|env|(?:model|global) setting \([a-z]+\))|unknown \([^)\n]+\))\s*$'
---
The whole reply is one line in one of the provider's two forms: the known line
(`Context: <n>K of ~<n>K until auto-compact (<p>%) — limit <n>K from <source>`) or an unknown
line (`Context: unknown (<reason>)`, including the skill's fallback `status not available`).
Advice, a lead-in sentence or a second line cannot match.
