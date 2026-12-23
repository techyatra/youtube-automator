#!/usr/bin/env bash
# Pushes the data commit a workflow just made. Data files are rewritten whole by each run,
# so on a conflict the newer run's copy wins (-X theirs keeps the commit being replayed),
# and a stuck rebase is aborted before trying again.
for i in 1 2 3 4 5; do
  if git pull -q --rebase -X theirs --autostash && git push -q; then exit 0; fi
  git rebase --abort 2>/dev/null || true
  sleep $((i * 4))
done
echo "Could not push the data commit after 5 tries" >&2
exit 1
