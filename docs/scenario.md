# What happens when you ask about a bug?

[Open the interactive walkthrough locally](walkthrough.html) after downloading the source. GitHub displays the HTML source. The same screenshots appear below.

We ran this on macOS with OpenCode 1.19.6, a local Qwen model and self-hosted Multica. These light-mode screenshots are cropped to keep account and workspace details private. MSPD-13 is a synthetic issue with a real Git checkout and a deliberately broken CSV exporter.

## 1. Choose the project command

The [CSV example](../examples/opencode/mbd.md) gives this project a shortcut to the plugin’s verification skill. The operator has already configured the issue, approved plan, checkpoint and trusted test policy.

![OpenCode lists the CSV command and the verification skill](images/menu.png)

## 2. Ask the question

> /mbd MSPD-13 Do empty CSV exports still include the headers? Check column order too.

![The entire request in the OpenCode composer](images/ask.png)

The issue ID selects the destination. The project command supplies the instructions for running checks and saving results. The person asking the question never needs to mention Multica.

## 3. Follow the checks

OpenCode loaded [mbd-verification-before-completion](../plugins/mbd/skills/mbd-verification-before-completion/SKILL.md), read the [tests](../examples/csv/test_export.py) and [implementation](../examples/csv/export.py), and ran both checks against the checkpoint. Each verification saved a record. The second test exited with code 1 and returned a record ID, so the agent could still share the failure.

![The skill, source inspection, two verification commands and report publication](images/checks.png)

## 4. Read the answer

An empty export should contain the requested column names in order. The exporter only calls `writeheader()` when records exist. The agent identified the cause and suggested moving that call. The request was to check behavior, so the code stayed unchanged.

![The agent identifies the missing header and suggests a fix](images/answer.png)

## 5. Pick up the work in Multica

The final command posted the report and checked the saved text. A second run on the same checkpoint reused the existing records. Both the agent response and the issue show commit `4e81016d43d0`. CSV-02 stays open.

![Multica shows both verification outcomes and the sender’s evidence](images/multica-light.jpg)

The issue holds the checkpoint, checks, outcomes and report. The explanation and suggested fix stayed in the chat. The report grants no approval. Git carries the source.

## Configure the CSV example

The standard v0.1.0 shortcut takes one issue ID and shares the latest report. This optional example uses the same command name for a specific pair of CSV checks. Use a separate OpenCode configuration without another `/mbd` command. It does not interpret arbitrary development requests.

1. [Install the CLI and connect your project](../README.md#installation). Use your own approved CSV checkpoint and clean checkout containing both Python files at its root. The offline example alone cannot publish to Multica.
2. From the MBD source root, copy the example and the packaged skill into a fresh OpenCode configuration outside the tested checkout.

```sh
export XDG_CONFIG_HOME="$(mktemp -d)"
mkdir -p "$XDG_CONFIG_HOME/opencode/commands" "$XDG_CONFIG_HOME/opencode/skills"
cp examples/opencode/mbd.md "$XDG_CONFIG_HOME/opencode/commands/"
cp -R plugins/mbd/skills/mbd-verification-before-completion "$XDG_CONFIG_HOME/opencode/skills/"
```

3. In the parent directory of the tested checkout, create an operator-controlled `checks.json`. Set the absolute checkout path and review both tests before running them.

```json
{
  "checkout": "/absolute/path/to/csv-export",
  "checks": {
    "column-order": {"criterion": "CSV-01", "unittest": "test_export.ExportTests.test_column_order"},
    "empty-export": {"criterion": "CSV-02", "unittest": "test_export.ExportTests.test_empty_export"}
  }
}
```

4. Start OpenCode from that checkout in the same shell. Allow the skill and the four commands listed in the example for your issue. Replace MSPD-13 with your ID. The two verify commands and share-report write to the issue. Stop on missing receipts or a changed checkpoint.

## Other runs

- **MSPD-20** tracked development of the report command itself. Codex on a Pixel implemented the first version. Codex on Mac ran 78 tests at [4c53790](https://github.com/ADanMan/multica-based-development/commit/4c53790). OpenCode read the result in a fresh session using a project-specific helper.
- **MSPD-19** tracked a separate [CSV fix](../examples/fixed_export.py). Codex on Pixel changed the exporter. Claude Code on Mac reproduced both passing tests after an operator transferred the code via Git.
- **Signed handoff pilot** ran from Claude Code on Mac to Codex on Debian on a Pixel 8 Pro and back. A temporary ADB relay connected the Pixel to Multica CLI on Mac. MBD, Git and tests ran on each device. The relay is outside the package.
