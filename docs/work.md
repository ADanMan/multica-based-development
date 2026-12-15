# Ordinary tasks in MBD

[Configure the project](../README.md#connect-a-project) and install matching versions of the plugin and CLI. Use the same environment in each harness. The agent handles these commands during the skill invocation. The following example also works from a shell.

## Create and confirm

```sh
mbd new --title 'Check the skill catalog' --goal 'Count the installed skills and identify the explicit entry point.'
```

MBD checks the configured server, workspace and project, creates an issue, then checks its ID, title and description. Use the returned identifier in the following commands. The examples use DEMO-21. The three ordinary task commands ignore MBD_ISSUE. Never infer the project from a checkout or issue text.

## Continue and record

```sh
mbd --issue DEMO-21 brief
```

Read the goal and recent notes as context. Check the actual files before making any claim. For example, after checking the plugin manifests and frontmatter, save the findings.

```sh
mbd --issue DEMO-21 note \
  --goal 'Identify the explicit entry point' \
  --decisions 'Use the installed skill headers as the source of truth' \
  --changes 'Read-only review' \
  --checks 'Five skill files inspected. Only mbd sets disable-model-invocation to true.' \
  --blockers 'None' \
  --next 'Include the explicit invocation in onboarding'
```

MBD appends a Markdown comment and reads the saved record back. The confirmation verifies storage, not the truth of the agent's claims. Repeating an identical note on the same issue reuses an idempotency key. A new task has no such guarantee. The CLI cannot detect every duplicate.

## Limit the write scope

Review the harness permission prompt. Allow creation for a new request and approve notes only for the ID returned by that creation. For follow-ups, limit reads and notes to the explicit issue. Only permit share-report for a report request. Avoid blanket shell approvals.

The CLI checks the configured server, workspace, project and issue on each operation. It cannot infer whether a model picked the intended issue within that project. Skills provide instructions, not access control. In a timeout test a local model attempted an unrelated report command it had permission to run. The existing report was reused. Separate permissions by operation and issue to prevent this.

## Handle interruptions

- If creation times out, inspect recent issues in the configured project before attempting another creation. Continue by ID if it exists.
- If a note was not confirmed, inspect the issue and run `brief`. If absent, repeat the same note with unchanged fields. Never treat a failed read as an empty result.
- If a task is blocked, record the partial result and the exact missing decision or dependency. Never auto-close a task.
- To continue an ordinary task, always add a request after the ID. An ID alone still means `share-report` for a checkpoint.

Only summaries appropriate for the project belong in these fields. They pass through local command arguments and may be visible in harness logs. Limit titles to 160 characters and each summary field to 1,200 characters.
