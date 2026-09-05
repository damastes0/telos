#!/usr/bin/env bash
# telos.sh — the mechanical half of the telos conventions, run as a command
# instead of re-derived by a model on every invocation.
#
#   telos.sh lint    [dir]   check the board against the conventions
#   telos.sh next    [dir]   the next thing to work on (next-work rule)
#   telos.sh board   [dir]   open tasks and planned milestones, one line each
#   telos.sh show    <task> [dir]   one task's criteria, deps and step count
#   telos.sh version [dir]   highest released/planned version and the next free
#
# Reports; never edits. lint exits 1 on findings; everything else exits 0.

set -uo pipefail

cmd=${1:-lint}
case "$cmd" in
  lint|next|board|show|version) shift ;;
  -h|--help|help) sed -n '2,12p' "$0" | sed 's/^# \?//'; exit 0 ;;
  *) echo "telos.sh: unknown command '$cmd' (lint|next|board|show|version)" >&2; exit 2 ;;
esac

if [ "$cmd" = show ]; then
  want=${1:-}
  [ -n "$want" ] || { echo "telos.sh show: needs a task name" >&2; exit 2; }
  shift
fi

cd "${1:-.}" 2>/dev/null || { echo "telos.sh: no such directory: ${1:-.}" >&2; exit 2; }
[ -d spec ] || { echo "telos.sh: no spec/ here — nothing to report."; exit 0; }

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

# Planned milestone versions, lowest first — the order the next-work rule uses.
milestones() {
  [ -d spec/milestones ] || return 0
  find spec/milestones -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort -V
}

# Field helpers. A task's title is the part of its `# <TYPE>-<slug>: Title`
# heading after the colon; a missing field prints nothing rather than failing.
title_of() { sed -n '1s/^# //p' "$1/detail.md" 2>/dev/null | sed 's/^[^:]*: *//'; }
field_of() {
  local line
  line=$(grep -m1 -F "**$2:**" "$1/detail.md" 2>/dev/null) || return 0
  line=${line#*"**$2:**"}
  printf '%s' "${line# }"
}
# grep -c exits 1 when it matches nothing and prints nothing for a missing file;
# both must still read as zero.
count_of() { local n; n=$(grep -c "$1" "$2" 2>/dev/null); printf '%s' "${n:-0}"; }

# ---------------------------------------------------------------- version ----
released_versions() {
  { ls -1 spec/done 2>/dev/null; git tag 2>/dev/null; } \
    | sed -E 's/^v//' | grep -E '^[0-9]+\.[0-9]+\.[0-9]+' | sort -Vu
}

if [ "$cmd" = version ]; then
  rel=$(released_versions); high=$(printf '%s' "$rel" | tail -n 1)
  echo "released:  ${high:-none}   ($(printf '%s' "$rel" | grep -c . ) total)"
  printf 'planned:   %s\n' "$(milestones | paste -sd' ' - | sed 's/^$/none/')"
  base=$(printf '%s\n%s\n' "$high" "$(milestones | tail -n 1 | sed 's/^v//')" \
         | grep -E '^[0-9]' | sort -V | tail -n 1)
  if [ -z "$base" ]; then
    echo "next free: 0.1.0 (nothing released or planned — propose a start)"
  else
    IFS=. read -r ma mi pa <<< "$base"
    echo "next free: patch $ma.$mi.$((pa+1))  minor $ma.$((mi+1)).0  major $((ma+1)).0.0"
    echo "           (a new milestone must be strictly above $base)"
  fi
  exit 0
fi

# ------------------------------------------------------------------ board ----
if [ "$cmd" = board ]; then
  echo "OPEN TASKS (spec/tasks/)"
  found=0
  for d in $( [ -d spec/tasks ] && ls -1d spec/tasks/*/ 2>/dev/null | sort ); do
    found=1; b=$(basename "$d")
    printf '  %-3s %-28s %-44s deps: %s\n' \
      "${b%%-*}" "${b#*-}" "$(title_of "${d%/}")" "$(field_of "${d%/}" 'Dependencies / related')"
  done
  [ "$found" = 1 ] || echo "  (none)"
  echo
  echo "PLANNED MILESTONES (spec/milestones/)"
  found=0
  while IFS= read -r v; do
    [ -n "$v" ] || continue; found=1; m="spec/milestones/$v"
    n=$(find "$m" -mindepth 1 -maxdepth 1 -type d | wc -l)
    done_n=$(count_of '^- \[x\]' "$m/plan.md")
    open_n=$(count_of '^- \[ \]' "$m/plan.md")
    printf '  %-10s %2d tasks  %d/%d steps  %s\n' "$v" "$n" "$done_n" \
      "$((done_n+open_n))" "$(find "$m" -mindepth 1 -maxdepth 1 -type d -exec basename {} \; \
                              | sed -E 's/^P[1-3]-//' | paste -sd' ' -)"
  done < <(milestones)
  [ "$found" = 1 ] || echo "  (none)"
  exit 0
fi

# ------------------------------------------------------------------- show ----
if [ "$cmd" = show ]; then
  d=$(task_dirs | grep -E "/(P[1-3]-)?${want}\$" | head -n 1)
  [ -n "$d" ] || d=$(task_dirs | grep -F "$want" | head -n 1)
  [ -n "$d" ] || { echo "telos.sh show: no task matching '$want'. Try: telos.sh board"; exit 0; }
  echo "$d"
  printf '%-12s %s\n' "title:" "$(title_of "$d")"
  for f in 'Priority' 'Area' 'Dependencies / related' 'Supersedes' 'Security notes'; do
    v=$(field_of "$d" "$f"); [ -n "$v" ] && printf '%-12s %s\n' "${f%% /*}:" "$v"
  done
  echo "criteria:"
  grep -E '^- \[[ x]\]' "$d/detail.md" 2>/dev/null | sed 's/^/  /' || echo "  (none listed)"
  if [ -f "$d/design.md" ]; then
    t=$(count_of '^- \[x\]' "$d/design.md"); o=$(count_of '^- \[ \]' "$d/design.md")
    printf '%-12s %s\n' "plan:" "$t/$((t+o)) steps ticked (design.md)"
  else
    printf '%-12s %s\n' "plan:" "none (single-step task — see detail.md)"
  fi
  exit 0
fi

# ------------------------------------------------------------------- next ----
if [ "$cmd" = next ]; then
  # Open P1s preempt the milestone, so they are reported first either way.
  p1=$( [ -d spec/tasks ] && ls -1d spec/tasks/P1-*/ 2>/dev/null | sed 's|.*/\(.*\)/|\1|' )
  [ -n "$p1" ] && { echo "preempting P1 (open P1 tasks outrank the milestone):";
                    printf '  %s\n' $p1; }
  v=$(milestones | head -n 1)
  if [ -n "$v" ]; then
    plan="spec/milestones/$v/plan.md"
    # ponytail: first unticked box wins; "blocked by" is flagged, not resolved.
    # Reading plan.md is still the caller's job for anything beyond "what's next".
    step=$(grep -n -m1 '^- \[ \]' "$plan" 2>/dev/null)
    if [ -n "$step" ]; then
      echo "next: $plan:${step%%:*}"
      echo "  ${step#*:}"
      printf '%s' "$step" | grep -qi 'blocked by' && echo "  ^ names a blocker — check the track it points at"
    else
      echo "next: milestone $v has no unticked steps — /telos-milestone-done $v"
    fi
  elif [ -n "$p1" ]; then
    echo "next: no milestone planned — work the P1s above, then the rest of spec/tasks/"
  else
    t=$( [ -d spec/tasks ] && ls -1d spec/tasks/*/ 2>/dev/null | sort | head -n 1 )
    [ -n "$t" ] && echo "next: no milestone planned — top task by priority: $(basename "${t%/}")" \
                || echo "next: board is empty — /telos-idea or /telos-task-create"
  fi
  exit 0
fi

# ------------------------------------------------------------------- lint ----
fail=0
err() { printf 'ERROR  %s\n' "$*"; fail=1; }

while IFS= read -r d; do
  [ -n "$d" ] || continue
  base=${d##*/}
  printf '%s' "$base" | grep -Eq "$NAME_RE" \
    || err "$d: name is not P<1-3>-<TYPE>-<slug> (types: ${TYPES//|/, })"
  [ -f "$d/detail.md" ] || err "$d: missing required detail.md"
done < <(task_dirs)

# The <TYPE>-<slug> handle is the stable identity — it must be unique.
while IFS= read -r handle; do
  [ -n "$handle" ] || continue
  err "handle '$handle' is used by more than one task:"
  task_dirs | grep -E "/P[1-3]-${handle}\$" | sed 's/^/         /'
done < <(task_dirs | sed -E 's|.*/P[1-3]-||' | sort | uniq -d)

planned=""
while IFS= read -r v; do
  [ -n "$v" ] || continue
  m="spec/milestones/$v"
  printf '%s' "$v" | grep -Eq "$SEMVER_RE" \
    || { err "$m: not a valid semver version"; continue; }
  planned="$planned$v"$'\n'
  if [ -f "$m/plan.md" ]; then
    grep -q '^## Baseline' "$m/plan.md" || err "$m/plan.md: no '## Baseline' block"
    grep -q '^## Coverage' "$m/plan.md" || err "$m/plan.md: no '## Coverage' table"
  else
    err "$m: missing plan.md"
  fi
done < <(milestones)

released=$(released_versions)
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

if [ -d spec/capabilities ]; then
  while IFS= read -r c; do
    [ -n "$c" ] || continue
    grep -q '^## Requirements' "$c" || err "$c: no '## Requirements' section"
  done < <(find spec/capabilities -maxdepth 1 -name '*.md' -type f)
fi

[ "$fail" -eq 0 ] && echo "telos.sh lint: clean."
exit "$fail"
