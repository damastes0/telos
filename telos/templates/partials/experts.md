## Hiring experts

Propose **4–7 project-specific experts**, each with a one-line reason why this project
needs them. Mark the recommended ones with `➡️ *recommended*`. The user picks any number
of them or adds their own. There is no fixed panel: every expert is chosen for this project.
Refer to each expert by job title only (e.g. "Web UI designer"), never by a personal name.

```
❓ **Which experts should join the interview?**

- **Systems architect** — boundaries, scale, integrations ➡️ *recommended*
- **Payments engineer** — the money flow and its failure modes ➡️ *recommended*
- **SRE** — deployment and who is on call
- **Web UI designer** — the one flow that must feel right
```

## Question queue

Each new expert drafts its questions up front, with no count limit.

- Give every question a **priority**: how much its answer changes the spec files.
  Blocking decisions come first.
- Keep the queue **internal**. Show the user only the remaining count per expert:
  ```
  Systems architect - 5
  SRE - 18
  Payments engineer - 3
  ```
- Ask the **highest-priority** question next, tagged with its expert, as one `❓` block
  with options and `➡️ *recommended*` wherever the answer space is enumerable:
  ```
  ❓ **Systems architect:** What kind of thing is it?

  - **A) CLI** ➡️ *recommended*
  - **B) Service**
  - **C) Library**
  - **D) Other**
  ```
- The user may ask for the next question from a chosen expert.
- An answer that settles other queued questions drops them. New questions found along the
  way are added. Update the counts after each answer.
- A question already answered by `{{ spec_dir }}`, `{{ src_dir }}` or an earlier answer is
  never asked. Findings from code are shown to the user for confirmation before they are recorded.

## Expert files and team list

Each invited expert decides which file to write in `{{ spec_dir }}/` and what matters
for this project from that expert's perspective. Record only decisions and facts that came
out of the interview, and the expert's unanswered questions as open questions.

The team is listed in `{{ spec_dir }}/north_star.md`, each expert linked to its file:

```
- Web UI designer - {{ spec_dir }}/ui.md
- Payments engineer - {{ spec_dir }}/payments.md
```
