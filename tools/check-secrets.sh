#!/usr/bin/env bash
set -uo pipefail

echo "== secrets scan (detect-secrets) =="
echo "Working directory: $(pwd)"

if ! uv tool run detect-secrets --version >/dev/null 2>&1; then
  echo "detect-secrets is not available as a uv tool."
  echo "Install it with: uv tool install detect-secrets"
  exit 2
fi

if [[ ! -f .secrets.baseline ]]; then
  echo "No .secrets.baseline found; creating one now."
  uv tool run detect-secrets scan > .secrets.baseline
  echo "Wrote .secrets.baseline. Review it, then commit it before re-running this scan."
fi

# detect-secrets only scans git-tracked files - `git add` new files first.
# `scan --baseline` always rewrites the file (its generated_at timestamp
# changes every run even with no new findings), so we diff the `results`
# section specifically rather than treating any file change as a failure.
before="$(python3 -c "import json; print(json.load(open('.secrets.baseline'))['results'])")"
uv tool run detect-secrets scan --baseline .secrets.baseline
after="$(python3 -c "import json; print(json.load(open('.secrets.baseline'))['results'])")"

if [[ "$before" != "$after" ]]; then
  echo "New (or changed) potential secrets found; baseline updated."
  echo "Review them with: uv tool run detect-secrets audit .secrets.baseline"
  echo "Then commit the updated .secrets.baseline."
  exit 1
fi

echo "No new secrets found."
