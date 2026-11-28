---
type: regex
target: last_message
weight: 2
pattern: 'local · /home/dev/work/shop/\.claude/settings\.local\.json · linux-native \(DETECTED\) · plan 2012c6c1[\s\S]*?-  "enableAllProjectMcpServers": true\n\+  "enabledMcpjsonServers": \[\n\+    "gh"\n\+  \]'
---
The reply holds the header line of the local-settings diff and its removed and added lines exactly
as the report gave them.
