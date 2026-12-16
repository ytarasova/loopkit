#!/bin/sh
# Runs the mod's tests: lays the mod out as a scratch plugin named loopkit, since `claude plugin test` needs hooks/hooks.json.
# ponytail: copies, not symlinks, so a stale scratch never lingers; the copy is removed on exit.
set -e
root=$(cd "$(dirname "$0")/.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir -p "$d/.claude-plugin"
cp -R "$root/mod/hooks" "$root/mod/types" "$d/"
sed 's#./mod/types#./types#' "$root/.claude-plugin/plugin.json" > "$d/.claude-plugin/plugin.json"
echo '{ "modules": ["./loopkit.ts"] }' > "$d/hooks/hooks.json"
claude plugin test "$d"
