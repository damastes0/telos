## Hiring experts

Propose **4–7 project-specific experts**, each with a one-line reason why this project
needs them. Mark the recommended ones with `➡️ *recommended*`. The user picks any number
of them or adds their own. There is no fixed panel: every expert is chosen for this project.
Refer to each expert by job title only (e.g. "Web UI designer"), never by a personal name.

```
❓ **Which experts should join the interview?**

- **A) Systems architect** — boundaries, scale, integrations ➡️ *recommended*
- **B) Payments engineer** — the money flow and its failure modes ➡️ *recommended*
- **C) SRE** — deployment and who is on call
- **D) Web UI designer** — the one flow that must feel right
```

## Expert files and team list

Each hired expert gets a directory `{{ spec_dir }}/experts/<slug>/`. `<slug>` is the job
title lowercased, words joined with `_` (e.g. `web_ui_designer`). Four short files, filled
only with what came out of the interview (unanswered questions become open questions
in `rules.md`):

- `persona.md`: a short description of the persona's character.
- `paths.md`: the source paths this persona cares about. Created empty; never filled now.
- `topics.md`: the persona's topics of interest (e.g. db, security, backup).
- `rules.md`: a short initial set of the persona's rules and work standards.

The team is listed in `{{ spec_dir }}/experts.md`, one line per expert with its directory:

```
systems_architect: {{ spec_dir }}/experts/systems_architect/
web_ui_designer:   {{ spec_dir }}/experts/web_ui_designer/
```

General project agreements that belong to no persona go in `{{ spec_dir }}/rules.md`; the
agreed shape of the project goes in `{{ spec_dir }}/architecture.md`.
