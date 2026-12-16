#!/bin/sh
# Runs the mod's tests in the shipped layout: the plugin's own manifest and hooks/hooks.json, with mod/ beside them,
# since `claude plugin test` needs hooks/hooks.json at the plugin root.
# ponytail: copies, not symlinks; the scratch folder is removed on exit.
set -e
root=$(cd "$(dirname "$0")/.." && pwd)
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir -p "$d/.claude-plugin" "$d/hooks" "$d/mod"
cp "$root/.claude-plugin/plugin.json" "$d/.claude-plugin/"
cp "$root/hooks/hooks.json" "$d/hooks/"
cp -R "$root/mod/hooks" "$root/mod/types" "$root/mod/serve" "$d/mod/"
claude plugin test "$d"
