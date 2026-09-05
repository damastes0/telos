#!/usr/bin/env bash
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Usage: $0 <destination-directory>" >&2
  exit 1
fi

destination_dir="$1"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source_conventions_glob="$script_dir/src/telos/telos-conventions"*.md
source_script="$script_dir/src/telos/telos.sh"
source_commands_dir="$script_dir/src/commands"
source_agents_dir="$script_dir/src/agents"
source_claude_file="$script_dir/src/CLAUDE.md"
source_project_rules="$script_dir/src/rules/project.md"

mkdir -p "$destination_dir/.claude/commands" "$destination_dir/.claude/agents" "$destination_dir/.claude/rules" "$destination_dir/.claude/telos"

rm -f "$destination_dir/.claude/telos-conventions"*.md "$destination_dir/.claude/telos-lint.sh" "$destination_dir/.claude/telos.sh" "$destination_dir/.claude/telos/telos-conventions"*.md
cp -f $source_conventions_glob "$destination_dir/.claude/telos/"
cp -f "$source_script" "$destination_dir/.claude/telos/telos.sh"
chmod +x "$destination_dir/.claude/telos/telos.sh"
cp -f "$source_claude_file" "$destination_dir/CLAUDE.md"
rm -f "$destination_dir/.claude/commands"/telos-*.md
cp -f "$source_commands_dir"/*.md "$destination_dir/.claude/commands/"
cp -f "$source_agents_dir"/*.md "$destination_dir/.claude/agents/"
if [ ! -f "$destination_dir/.claude/rules/project.md" ]; then
  cp "$source_project_rules" "$destination_dir/.claude/rules/project.md"
fi

echo "Telos files installed in $destination_dir"
