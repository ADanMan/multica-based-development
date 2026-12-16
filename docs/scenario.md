# From a plain-English request to a Multica work note

This run used OpenCode on macOS with a local Qwen model, the [stock v0.2.0 command](https://github.com/ADanMan/multica-based-development/blob/v0.2.0/.opencode/commands/mbd.md) and a configured self-hosted Multica project. The screenshots show the same session and issue, cropped to keep account and workspace details private.

![A request in OpenCode, two verified files and a note on MSPD-25](images/workflow.svg)

For a step-by-step view, open [walkthrough.html](walkthrough.html) locally from a checkout of this branch. Use the arrow keys or select a step. GitHub displays the HTML source.

## 1. Ask in OpenCode

Type `/mbd` and select the project command.

![OpenCode suggests the installed MBD command](images/picker.png)

> /mbd Check both release downloads against SHA256SUMS. Do they match?

![The complete request in OpenCode](images/prompt.png)

The question contains no issue ID, destination or instruction to save anything. The project settings supply the destination.

## 2. Watch the agent create the issue

The agent chose a title and described what would count as a complete answer. MBD created the issue, read it back and confirmed **MSPD-25**. The command below came from the agent.

![OpenCode shows the issue creation and the ID returned by Multica](images/created.png)

## 3. Check the actual files

The agent ran `shasum -a 256 -c SHA256SUMS` on the released plugin ZIP and Python wheel. Both files returned `OK`. It saved a note and answered the question in OpenCode.

![Two OK results, the note command and the agent’s reply](images/checked.png)

## 4. Open the same issue in Multica

The title and acceptance criteria came from step 2. Compare the issue ID with the one in the agent’s reply.

![Multica shows MSPD-25 and its original goal](images/issue.jpg)

## 5. Read the result without the chat

The agent recorded the goal, decisions, changes, checks, blockers and next step. MBD read back the saved comment. We also checked it separately through Multica CLI. The issue stayed in Todo. A successful check does not close an issue.

![Multica shows the command, both filenames, short hashes and exit code](images/note.jpg)

## Try it with the release files

1. [Install MBD and connect a project](../README.md#installation). Use the default OpenCode command. A new request creates a real issue in the configured project.
2. Download `mbd-plugins-0.2.0.zip`, `multica_based_development-0.2.0-py3-none-any.whl` and `SHA256SUMS` from the [v0.2.0 release](https://github.com/ADanMan/multica-based-development/releases/tag/v0.2.0). Keep all three files together.
3. Open that folder in OpenCode and submit the request from step 1. Review permissions for the intended project, commands and returned issue ID.
4. Open the returned issue. Compare the filenames and the result with your own terminal output.

```sh
shasum -a 256 -c SHA256SUMS
```

On Linux, use `sha256sum -c SHA256SUMS`. A match means the files agree with the checksum list. It does not establish who published the files.

[Continue by ID or recover an interrupted write](work.md) · [Earlier CSV walkthrough](https://github.com/ADanMan/multica-based-development/blob/v0.1.0/docs/scenario.md)
