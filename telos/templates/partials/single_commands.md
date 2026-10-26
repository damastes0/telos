For board and spec files use the file tools (Read, Write, Edit, Glob), never
shell `cat`, `echo` or `mkdir -p`: Write creates parent directories. Run each
needed shell command alone, one per tool call: no `cd`, no `;`, `&&` or pipe
chains. Use relative `{{ board_dir }}/...` paths so the allowlist prefix rules
(`ls {{ board_dir }}/`, `mv {{ board_dir }}/`, `rm -r {{ board_ideas_dir }}/`, `rm -r {{ board_propose_dir }}/`,
`telos project`) match.
