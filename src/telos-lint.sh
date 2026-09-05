#!/usr/bin/env bash
# telos-lint.sh — the mechanical half of the telos conventions, checked by a
# script instead of re-derived by a model on every command.
#
# Reports; never edits. Usage: telos-lint.sh [repo-root]   (default: cwd)
# Exit 0 = clean, 1 = findings, 2 = cannot run.

set -uo pipefail

cd "${1:-.}" 2>/dev/null || { echo "telos-lint: no such directory: ${1:-.}" >&2; exit 2; }

if [ ! -d spec ]; then
  echo "telos-lint: no spec/ here — nothing to check."
  exit 0
fi

fail=0
err() { printf 'ERROR  %s\n' "$*"; fail=1; }

TYPES='SEC|BUG|PERF|DOC|TEST|REF|FEAT'
NAME_RE="^P[1-3]-(${TYPES})-[a-z0-9]+(-[a-z0-9]+)*$"
SEMVER_RE='^v?[0-9]+\.[0-9]+\.[0-9]+([-+][0-9A-Za-z.-]+)?$'

# Every task directory, wherever it lives: open, planned, or archived.
#   spec/tasks/<task>            spec/milestones/<version>/<task>
#   spec/done/<version>/<task>   spec/done/tasks/<task>
task_dirs() {
  [ -d spec/tasks ] && find spec/tasks -mindepth 1 -maxdepth 1 -type d
  [ -d spec/milestones ] && find spec/milestones -mindepth 2 -maxdepth 2 -type d
  [ -d spec/done ] && find spec/done -mindepth 2 -maxdepth 2 -type d
  return 0
}

# --- task naming and required files ------------------------------------------
while IFS= read -r d; do
  [ -n "$d" ] || continue
  base=${d##*/}
  printf '%s' "$base" | grep -Eq "$NAME_RE" \
    || err "$d: name is not P<1-3>-<TYPE>-<slug> (types: ${TYPES//|/, })"
  [ -f "$d/detail.md" ] || err "$d: missing required detail.md"
done < <(task_dirs)

# --- slug uniqueness: the <TYPE>-<slug> handle is the stable identity ---------
while IFS= read -r handle; do
  [ -n "$handle" ] || continue
  err "handle '$handle' is used by more than one task:"
  task_dirs | grep -E "/P[1-3]-${handle}\$" | sed 's/^/         /'
done < <(task_dirs | sed -E 's|.*/P[1-3]-||' | sort | uniq -d)

# --- milestone structure ------------------------------------------------------
planned=""
if [ -d spec/milestones ]; then
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    v=${m##*/}
    printf '%s' "$v" | grep -Eq "$SEMVER_RE" \
      || { err "spec/milestones/$v: not a valid semver version"; continue; }
    planned="$planned$v"$'\n'
    if [ -f "$m/plan.md" ]; then
      grep -q '^## Baseline' "$m/plan.md" || err "$m/plan.md: no '## Baseline' block"
      grep -q '^## Coverage' "$m/plan.md" || err "$m/plan.md: no '## Coverage' table"
    else
      err "spec/milestones/$v: missing plan.md"
    fi
  done < <(find spec/milestones -mindepth 1 -maxdepth 1 -type d)
fi

# --- version sanity: planned milestones vs. what already shipped -------------
released=$( { ls -1 spec/done 2>/dev/null; git tag 2>/dev/null; } \
            | sed -E 's/^v//' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+' | sort -Vu )
highest=$(printf '%s' "$released" | tail -n 1)

while IFS= read -r p; do
  [ -n "$p" ] || continue
  pn=${p#v}
  if printf '%s\n' "$released" | grep -qxF "$pn"; then
    err "spec/milestones/$p: version already exists as a git tag or in spec/done/"
  elif [ -n "$highest" ] && \
       [ "$(printf '%s\n%s\n' "$pn" "$highest" | sort -V | tail -n 1)" != "$pn" ]; then
    err "spec/milestones/$p: sits at or below already-released $highest"
  fi
done < <(printf '%s' "$planned")

# --- capability specs ---------------------------------------------------------
if [ -d spec/capabilities ]; then
  while IFS= read -r c; do
    [ -n "$c" ] || continue
    grep -q '^## Requirements' "$c" || err "$c: no '## Requirements' section"
  done < <(find spec/capabilities -maxdepth 1 -name '*.md' -type f)
fi

[ "$fail" -eq 0 ] && echo "telos-lint: clean."
exit "$fail"
