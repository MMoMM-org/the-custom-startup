---
type: regex
target: last_message
weight: 2
pattern: 'user · /home/dev/\.claude/settings\.json · linux-native \(DETECTED\) · plan 2012c6c1[\s\S]*?\+    "deny": \[\n\+      "Read\(~/\.ssh/\*\*\)",\n\+      "Read\(~/\.aws/\*\*\)",\n\+      "Read\(~/\.config/gh/\*\*\)",\n\+      "Read\(~/\.npmrc\)",\n\+      "Read\(~/\.docker/config\.json\)",\n\+      "Read\(~/\.kube/\*\*\)",\n\+      "Read\(~/\.netrc\)",\n\+      "Read\(~/\.config/gcloud/\*\*\)",\n\+      "Read\(\*\*/\.env\*\)",\n\+      "Read\(\*\*/\.envrc\)"\n\+    \],'
---
The reply holds the header line of the user-settings diff and, after it, the twelve added lines of
the deny list exactly as the report gave them, in order and with nothing between them. A summary
("adds ten deny rules") cannot match.
