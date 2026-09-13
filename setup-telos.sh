#!/usr/bin/env bash
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Usage: $0 <destination-directory>" >&2
  exit 1
fi

destination_dir="$1"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$destination_dir/.claude"

# Telos owns exactly these paths and nothing else. It never writes CLAUDE.md:
# that file belongs to the project, and a workflow that overwrites it stops the
# project from having instructions of its own.
rm -f "$destination_dir/.claude/commands"/telos-*.md \
      "$destination_dir/.claude/telos/telos-conventions"*.md

# src/ai/ mirrors .claude/ one-to-one, so the install is a straight copy.
cp -Rf "$script_dir/src/ai/." "$destination_dir/.claude/"
chmod +x "$destination_dir/.claude/telos/telos.sh"

# Files earlier versions installed, which nothing reads any more. The project's
# own CLAUDE.md is deliberately not touched, even if an old install wrote it.
stale=""
for f in ".claude/telos-conventions.md" ".claude/telos-conventions-tasks.md" \
         ".claude/telos-conventions-plan.md" ".claude/telos-conventions-apply.md" \
         ".claude/telos-conventions-release.md" ".claude/telos-lint.sh" \
         ".claude/telos.sh" ".claude/rules/project.md" \
         ".claude/commands/telos-project-rules.md"; do
  if [ -e "$destination_dir/$f" ]; then rm -f "$destination_dir/$f"; stale="$stale $f"; fi
done
rmdir "$destination_dir/.claude/rules" 2>/dev/null || true

# Older telos shipped these under generic, unprefixed names, straight into the
# project's own agent namespace. Remove only the copies telos actually wrote —
# a file someone else authored under the same name is theirs, and stays.
kept=""
while IFS='|' read -r f marker; do
  target="$destination_dir/.claude/agents/$f"
  [ -f "$target" ] || continue
  if grep -qF "$marker" "$target"; then rm -f "$target"; stale="$stale .claude/agents/$f"
  else kept="$kept .claude/agents/$f"; fi
done <<'AGENTS'
deep-reasoner.md|You are a deep reasoning specialist.
fact-checker.md|You are a fact-finding and verification agent.
fast-worker.md|You are a fast execution specialist.
AGENTS

echo "Telos installed in $destination_dir"
echo "  .claude/telos/        conventions + telos.sh"
echo "  .claude/commands/     $(ls "$script_dir/src/ai/commands" | wc -l) slash commands"
echo "  .claude/skills/telos/ workflow skill (auto-discovered)"
echo "  .claude/agents/       $(ls "$script_dir/src/ai/agents" | wc -l) subagents"
[ -n "$stale" ] && echo "  removed stale:$stale"
[ -n "$kept" ] && echo "  left alone (not written by telos):$kept"
echo
echo "CLAUDE.md was not touched — it is yours. Run '.claude/telos/telos.sh doctor' to verify the install."
