---
name: mbd-brainstorming
description: Use alongside Superpowers brainstorming to connect a design and its acceptance criteria to a Multica issue.
---

Confirm the project and document audience. Keep the brief, alternatives, constraints and open questions in a draft. Give each acceptance criterion a stable ID on its own Markdown line.

```md
- [CSV-02] Return the header row even if there are no records.
```

Keep shared constraints outside criterion lines. A change to shared text requires review of dependent steps. Link the document ID through issue metadata. Use mbd write-design with the document ID and the base revision. Read back the exact revision and SHA-256. Design approval alone never authorizes execution of a plan. In a bounded run use mbd-pass run for write-design so its receipt is recorded.
