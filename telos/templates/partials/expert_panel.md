## Expert panel discussion

Each expert in the panel drafts its questions up front, with no count limit.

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
