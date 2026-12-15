# How a task moves across interfaces

## From a slash command to an issue comment

We installed the project command in OpenCode on macOS and selected it in the command menu.

![Native command suggestion](images/menu.jpg)

The entire request was `/mbd MSPD-13`. The issue already contained a signed plan, a checkpoint and two verification receipts from the cross-device run.

![Submitting only a slash command and an issue ID](images/command.jpg)

OpenCode expanded the command and invoked `mbd --issue MSPD-13 share-report`. MBD read the latest checkpoint, matched the receipts and posted the summary to that same issue.

![The command result in OpenCode](images/result.jpg)

The Multica comment shows the same commit. The sender reported CSV-01 as passing. The receiving side verified CSV-01 and found CSV-02 failing. Repeating the operation with the same snapshot left one report comment.

![The saved report in the Multica activity feed](images/saved.jpg)

These are cropped screenshots of actual sessions. The report captures a point in time. Later commits require fresh verification.

## Build a feature in MBD itself

A reviewer wanted to know which criteria passed without reading JSON comments. We used one Multica issue, MSPD-20, to track the new `mbd report` command.

### 1. Codex implements and verifies

An operator started an MBD session on Mac, read the issue through `mbd context` and transferred the brief and a Git bundle to a Pixel 8 Pro. Codex on Debian wrote the command and regression tests. On Mac we added a check for a checkpoint changing during a read. Codex ran the full suite in a clean clone of [4c53790](https://github.com/ADanMan/multica-based-development/commit/4c53790), then invoked a task-specific command to save the outcome to the issue. All 78 tests passed.

### 2. OpenCode reads the shared record

A separate OpenCode session on Mac used an operator command called `read-issue`. It called MBD context with the original session receipt. The response includes the commit, test count and deliberately failing example. No agent transcript was transferred.

![A new OpenCode session answers from the Multica issue](images/read.jpg)

### 3. OpenCode publishes the evidence

We asked OpenCode to run `publish-report MSPD-20`. This was a local helper for the demo. It ran the new read-only report against a separate CSV test fixture, checked the expected revision of MSPD-20, saved the table through Multica CLI and read the issue back. The screenshot shows the successful command and response. An unrelated directory listing was denied by the demo's command allowlist.

![OpenCode saves and reads back the verification result](images/opencode.jpg)

### 4. Review in Multica

The actual issue now shows both the software test outcome and the fixture result. CSV-02 remained open on the deliberately broken fixture, exactly as the new command should report it.

![Multica displays the report saved by OpenCode](images/issue.jpg)

### Apply the same pattern

The earlier read-issue and publish-report helpers are specific to our workspace. The released /mbd shortcut publishes a separate comment instead of updating an issue description. You can use the installed commands directly. Keep issue IDs, profiles and policies under operator control.

```sh
mbd --issue "$issue" context --attempt-id "$attempt"
mbd --issue "$issue" report > report.md
```

Review report.md. To put the result in Multica, paste it into the issue or use your own approved CLI workflow. Check the revision before updating a description and read it back afterward. The report itself never writes.

## Another example: fix the exporter

A different issue tracked a CSV with no header row when a filter returned zero records. Codex on Pixel ran the tests, moved header generation outside the conditional and verified both cases. This screenshot shows the read-only Codex check after the fix.

<img src="images/pixel.png" width="430" alt="Codex verifies the CSV fix in Debian on a physical Pixel 8 Pro">

An operator transferred the code via Git bundle. Claude Code with a local Qwen model on Mac ran both tests in a fresh clone. The operator recorded the comparison through Multica CLI. The example commit belongs to the standalone exporter.

![The recorded before and after results in Multica](images/multica.jpg)

Run the [original](../examples/csv/export.py) and [corrected](../examples/fixed_export.py) versions locally with the same [tests](../examples/csv/test_export.py).

```sh
python3 -m examples.roundtrip
python3 -m examples.roundtrip --fixed
```

### Scope of the signed handoff test

The supervised examples above used explicit operator steps. Separately, we tested the signed handoff on a synthetic issue. Claude Code on Mac published a checkpoint, Codex on Pixel resumed by issue ID and a fresh Claude Code session received the return handoff. Both sides independently identified the failing test. The pilot used a temporary ADB relay to Multica CLI on Mac. MBD, Git and tests ran on each device.
