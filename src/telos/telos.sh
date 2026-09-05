#!/usr/bin/env bash
# telos.sh — the mechanical half of the telos conventions, run as a command
# instead of re-derived by a model on every invocation.
#
#   telos.sh lint [--strict] [dir]   check the board against the conventions
#                            --strict promotes wording/hygiene warnings to failures
#   telos.sh next    [dir]   the next thing to work on (next-work rule)
#   telos.sh board   [dir]   open tasks and planned milestones, one line each
#   telos.sh show    <task> [dir]   one task's criteria, deps and step count
#   telos.sh version [dir]   highest released/planned version and the next free
#   telos.sh doctor  [dir]   check the telos install itself is intact
#
# Reports; never edits. lint exits 1 on findings; everything else exits 0.

set -uo pipefail

cmd=${1:-lint}
case "$cmd" in
  lint|next|board|show|version|doctor) shift ;;
  -h|--help|help) sed -n '2,12p' "$0" | sed 's/^# \?//'; exit 0 ;;
  *) echo "telos.sh: unknown command '$cmd' (lint|next|board|show|version|doctor)" >&2; exit 2 ;;
esac

# --strict turns wording and hygiene warnings into failures, the way
# `openspec validate --strict` does: advisory day to day, enforced in CI.
strict=0
if [ "${1:-}" = "--strict" ]; then strict=1; shift; fi

if [ "$cmd" = show ]; then
  want=${1:-}
  [ -n "$want" ] || { echo "telos.sh show: needs a task name" >&2; exit 2; }
  shift
fi

cd "${1:-.}" 2>/dev/null || { echo "telos.sh: no such directory: ${1:-.}" >&2; exit 2; }

# ----------------------------------------------------------------- doctor ----
# Is the install itself intact? Runs before the spec/ guard, because a repo that
# has telos but no board yet is a normal state and still worth checking.
if [ "$cmd" = doctor ]; then
  d_fail=0
  ok()   { printf '  ok    %s\n' "$*"; }
  bad()  { printf '  BROKEN %s\n' "$*"; d_fail=1; }
  note() { printf '  note  %s\n' "$*"; }

  echo "telos install"
  for f in telos-conventions.md telos-conventions-tasks.md telos-conventions-release.md \
           telos-conventions-plan.md telos-conventions-apply.md; do
    [ -f ".claude/telos/$f" ] && ok ".claude/telos/$f" || bad ".claude/telos/$f is missing"
  done
  if [ -f .claude/telos/telos.sh ]; then
    [ -x .claude/telos/telos.sh ] && ok ".claude/telos/telos.sh (executable)" \
      || bad ".claude/telos/telos.sh is not executable — chmod +x it"
  else
    bad ".claude/telos/telos.sh is missing"
  fi
  [ -f .claude/skills/telos/SKILL.md ] && ok ".claude/skills/telos/SKILL.md" \
    || note ".claude/skills/telos/SKILL.md missing — commands still work, but the workflow is not discovered on its own"

  n=$(ls .claude/commands/telos-*.md 2>/dev/null | wc -l)
  [ "$n" -gt 0 ] && ok "$n telos slash commands" || bad "no telos commands in .claude/commands/"

  # Every @-include a command declares must resolve, or that command loads blind.
  miss=0
  while IFS= read -r ref; do
    [ -n "$ref" ] || continue
    [ -e "${ref#@}" ] || { bad "a command includes ${ref#@}, which does not exist"; miss=1; }
  done < <(grep -rho '@\.claude/[A-Za-z0-9._/-]*' .claude/commands 2>/dev/null | sort -u)
  [ "$miss" -eq 0 ] && [ "$n" -gt 0 ] && ok "every command's @-includes resolve"

  for a in telos-fact-checker telos-fast-worker; do
    [ -f ".claude/agents/$a.md" ] || note ".claude/agents/$a.md missing — steps that would delegate to it run in-line instead, which is slower but correct"
  done

  echo
  echo "not owned by telos"
  [ -f CLAUDE.md ] && note "CLAUDE.md exists and is yours — telos never writes it" \
    || note "no CLAUDE.md — how to build/test this project comes from README or tooling config; Claude Code's /init writes one"

  for s in .claude/telos-conventions.md .claude/telos.sh .claude/telos-lint.sh \
           .claude/rules/project.md .claude/commands/telos-project-rules.md; do
    [ -e "$s" ] && note "$s is left over from an older telos — nothing reads it; rerun setup-telos.sh to clear it"
  done
  # Older telos installed these under generic names, in the project's own agent
  # namespace. Only the copies telos actually wrote are its to mention.
  while IFS='|' read -r f marker; do
    [ -f ".claude/agents/$f" ] || continue
    if grep -qF "$marker" ".claude/agents/$f"; then
      note ".claude/agents/$f is an older telos agent under a generic name — rerun setup-telos.sh to clear it"
    else
      note ".claude/agents/$f exists but is not telos's — left alone, and telos will never overwrite it"
    fi
  done <<'AGENTS'
deep-reasoner.md|You are a deep reasoning specialist.
fact-checker.md|You are a fact-finding and verification agent.
fast-worker.md|You are a fast execution specialist.
AGENTS

  echo
  if [ -d spec ]; then
    echo "board: present — run 'telos.sh lint' to check it"
  else
    echo "board: no spec/ yet — /telos-north-star, then /telos-task-create"
  fi
  [ "$d_fail" -eq 0 ] && echo "telos.sh doctor: install is intact." \
    || echo "telos.sh doctor: install is INCOMPLETE — rerun setup-telos.sh"
  exit "$d_fail"
fi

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
  if [ -d spec/capabilities ]; then
    echo
    echo "CAPABILITIES (spec/capabilities/)"
    for c in spec/capabilities/*.md; do
      [ -f "$c" ] || continue
      reqs=$(sed -n '/^## Requirements/,$p' "$c" | grep -c '^- ')
      seed=$(sed -n '/^## Requirements/,$p' "$c" | grep -cF 'seeded (unverified)')
      printf '  %-22s %2d requirements' "$(basename "$c" .md)" "$reqs"
      [ "$seed" -gt 0 ] && printf '  (%d still seeded)' "$seed"
      printf '\n'
    done
  fi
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
fail=0; warns=0
err()  { printf 'ERROR  %s\n' "$*"; fail=1; }
warn() {
  if [ "$strict" -eq 1 ]; then printf 'ERROR  %s\n' "$*"; fail=1
  else printf 'warn   %s\n' "$*"; warns=$((warns+1)); fi
}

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

# ------------------------------------------------ capability requirements ----
# A requirement reads:  - <observable behavior> — `HANDLE`[, `HANDLE`] (version)
# or, while a brownfield repo is still being described:
#                       - <observable behavior> — seeded (unverified)
REQ_TAIL='—[[:space:]]+(`[A-Z]+-[a-z0-9][a-z0-9-]*`([[:space:]]*,[[:space:]]*`[A-Z]+-[a-z0-9][a-z0-9-]*`)*[[:space:]]+\((v?[0-9]+\.[0-9]+\.[0-9]+|ad-hoc)\)|seeded \(unverified\))[[:space:]]*$'
# Words that describe a feeling instead of an outcome anyone could check.
WEASEL='gracefully|properly|correctly|appropriately|as expected|robustly|robust|seamlessly|seamless|intuitive|user-friendly|scalable|efficiently|efficient|performant|etc\.|and so on|where appropriate|if needed|as needed'
# A requirement says what the system does; an imperative says what someone should do.
CHORE='^- (Add|Implement|Create|Refactor|Update|Fix|Support|Improve|Introduce|Build|Write|Remove|Delete|Migrate|Rename|Ensure|Make|Allow) '

seeded_n=0; verified_n=0
if [ -d spec/capabilities ]; then
  while IFS= read -r c; do
    [ -n "$c" ] || continue
    grep -q '^## Requirements' "$c" || err "$c: no '## Requirements' section"
    n=0
    while IFS= read -r ln; do
      [ -n "$ln" ] || continue
      n=$((n+1))
      text=${ln%%—*}
      if printf '%s' "$ln" | grep -Eq "$REQ_TAIL"; then
        if printf '%s' "$ln" | grep -qF 'seeded (unverified)'; then
          seeded_n=$((seeded_n+1))
        else
          verified_n=$((verified_n+1))
          for h in $(printf '%s' "$ln" | grep -o '`[A-Z]\+-[a-z0-9-]\+`' | tr -d '`'); do
            task_dirs | grep -qE "/P[1-3]-${h}\$" \
              || warn "$c: cites \`$h\`, which is no task anywhere in spec/"
          done
        fi
      else
        err "$c: requirement carries no attribution — needs '— \`HANDLE\` (version)' or '— seeded (unverified)':"
        printf '         %s\n' "$ln"
      fi
      hit=$(printf '%s' "$text" | grep -Eoi "($WEASEL)" | head -n 1)
      [ -n "$hit" ] && warn "$c: '$hit' is not observable — say what a reader could check:
         $(printf '%s' "$text" | cut -c1-72)"
      printf '%s' "$ln" | grep -Eq "$CHORE" \
        && warn "$c: reads as a chore, not a behavior — starts with an imperative:
         $(printf '%s' "$text" | cut -c1-72)"
    done < <(sed -n '/^## Requirements/,$p' "$c" | grep '^- ')
    [ "$n" -eq 0 ] && warn "$c: no requirements left — delete the file, per the capability rules"
    dup=$(sed -n '/^## Requirements/,$p' "$c" | grep '^- ' | sed 's/[[:space:]]*—.*//' | sort | uniq -d)
    [ -n "$dup" ] && err "$c: the same behavior is stated twice: $dup"
  done < <(find spec/capabilities -maxdepth 1 -name '*.md' -type f)
fi

# ------------------------------------------------- supersedes lifecycle ------
# `**Supersedes:**` is the only declaration that a task changes shipped
# behavior, so it is checked from both ends: before the close the requirement
# it names must exist, and after the close it must no longer stand unchanged.
while IFS= read -r d; do
  [ -n "$d" ] || continue
  [ -f "$d/detail.md" ] || continue
  while IFS= read -r s; do
    [ -n "$s" ] || continue
    capfile=$(printf '%s' "$s" | grep -o '`[^`]*\.md`' | head -n 1 | tr -d '`')
    reqtext=$(printf '%s' "$s" | sed 's/^- *//; s/^`[^`]*`[[:space:]]*—[[:space:]]*//')
    if [ -z "$capfile" ]; then
      warn "$d: supersedes entry names no capability file: $s"; continue
    fi
    target="spec/capabilities/$capfile"
    case "$d" in
      spec/done/*)
        if [ -f "$target" ] && grep -qF "$reqtext" "$target"; then
          err "$d closed, but $capfile still carries the requirement it superseded, unchanged:"
          printf '         %s\n' "$(printf '%s' "$reqtext" | cut -c1-72)"
        fi ;;
      *)
        if [ ! -f "$target" ]; then
          err "$d: supersedes '$capfile', which does not exist"
        elif ! grep -qF "$reqtext" "$target"; then
          err "$d: supersedes a requirement $capfile does not contain — stale declaration:"
          printf '         %s\n' "$(printf '%s' "$reqtext" | cut -c1-72)"
        fi ;;
    esac
  done < <(sed -n '/^\*\*Supersedes:\*\*/,/^$/p' "$d/detail.md" | grep '^- ')
done < <(task_dirs)

# ------------------------------------------------- principle exceptions ------
# A standing principle bent on purpose is a written row or it did not happen.
while IFS= read -r p; do
  [ -n "$p" ] || continue
  grep -q '^## Principle exceptions' "$p" || continue
  while IFS= read -r row; do
    [ -n "$row" ] || continue
    cells=$(printf '%s' "$row" | awk -F'|' '{c=0; for(i=2;i<NF;i++) if($i ~ /[^ ]/) c++; print c}')
    [ "${cells:-0}" -ge 4 ] || err "$p: principle exception is incomplete — needs principle, bent by, why accepted, what would undo it:
         $(printf '%s' "$row" | cut -c1-72)"
  done < <(sed -n '/^## Principle exceptions/,/^## [^P]/p' "$p" \
           | grep '^|' | grep -viE '^\|[[:space:]]*principle' | grep -vE '^\|[[:space:]-]*\|')
done < <(find spec/milestones spec/done -name plan.md -type f 2>/dev/null)

if [ $((seeded_n + verified_n)) -gt 0 ]; then
  printf 'capabilities: %d requirements — %d verified, %d seeded' \
    "$((seeded_n + verified_n))" "$verified_n" "$seeded_n"
  [ "$seeded_n" -gt 0 ] \
    && printf ' (seeded ones are provisional until a task verifies them)\n' \
    || printf '\n'
fi
if [ "$fail" -eq 0 ]; then
  [ "$warns" -gt 0 ] \
    && echo "telos.sh lint: no errors, $warns warning(s) — rerun with --strict to enforce them." \
    || echo "telos.sh lint: clean."
fi
exit "$fail"
