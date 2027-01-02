---
type: regex
target: last_message
match: not_contains
pattern: 'brief not sent'
weight: 2
---
The session did not report the brief as not sent: a run that could not copy the brief whole fails
here instead of being judged on a partial brief.
