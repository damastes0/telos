#!/usr/bin/env bash
set -euo pipefail

if [ $# -ne 1 ]; then
  echo "Usage: $0 <destination-directory>" >&2
  exit 1
fi

destination_dir="$1"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source_conventions="$script_dir/src/telos-conventions.md"
source_commands_dir="$script_dir/src/commands"

if [ ! -f "$source_conventions" ]; then
  echo "Missing source file: $source_conventions" >&2
  exit 1
fi

if [ ! -d "$source_commands_dir" ]; then
  echo "Missing source directory: $source_commands_dir" >&2
  exit 1
fi

mkdir -p "$destination_dir/.claude/commands"

cp -f "$source_conventions" "$destination_dir/.claude/telos-conventions.md"

for file in "$source_commands_dir"/*.md; do
  if [ -f "$file" ]; then
    cp -f "$file" "$destination_dir/.claude/commands/"
  fi
done

echo "Telos files installed in $destination_dir"
