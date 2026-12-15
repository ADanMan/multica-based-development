# Multica-based Development

**Work in your preferred interface. Keep project context in Multica.**

Multica-based Development (MBD) is a way to work across coding tools without asking the next person or agent to reconstruct the project from chat history. You can plan in Claude Code, implement in Codex, review the diff in VS Code and check progress in Multica. The issue connects those steps.

## One command to share the result

Type `/mbd MSPD-13` in OpenCode. The command posts the latest verification table to that Multica issue and reads it back. No extra prompt is needed. The issue must already have an MBD checkpoint.

![The actual OpenCode prompt with /mbd MSPD-13](docs/images/command.jpg)

| OpenCode · command result | Multica · saved comment |
| --- | --- |
| ![OpenCode confirms publication and shows CSV-02 failed](docs/images/result.jpg) | ![Multica shows the verification report for the same commit](docs/images/saved.jpg) |

The two screenshots show the same commit. CSV-01 passed. CSV-02 failed and stayed open. Sharing the report does not run tests, claim the issue or approve a plan. The operator controls which workspace and project the command can access.

[How it works](#five-working-principles) · [Real walkthrough](docs/scenario.md) · [Try it offline](#try-it-offline) · [Install the plugin](#installation)

## Five working principles

1. **Start from an issue.** Give the work a stable ID. Record the goal, constraints and acceptance criteria where the team can find them.
2. **Make decisions durable.** Link the exact design revision and the plan that was approved. If the design changes, revisit the affected work.
3. **Leave a checkpoint before switching tools.** Record the commit, what you tried, the remaining blocker and the next useful action. Share the code through Git.
4. **Resume by ID.** The next person or agent reads the issue, checks the plan and verifies the checkout. They should not need your previous chat.
5. **Bring evidence back.** Run the checks on the receiving machine. Record failures as well as successes. A successful handoff can still leave an open bug.

## Building MBD with MBD

We used MBD to build a feature in this repository. A reviewer needed to see the outcome of a handoff without digging through JSON. The work became **MSPD-20**, a read-only Markdown report.

**Codex** implemented the first version on a Pixel. On the Mac, Codex ran 78 tests on [commit 4c53790](https://github.com/ADanMan/multica-based-development/commit/4c53790) and saved the results in Multica.

**OpenCode** opened the same issue on Mac. A new session could answer “What did Codex verify?” without receiving the Codex transcript.

![OpenCode reads the issue and reports the commit and test count](docs/images/read.jpg)

**Multica** holds the shared record. OpenCode saved the live report through a project command. The new feature passed its tests and correctly reported a deliberately failing CSV example. Those are two separate outcomes.

![MSPD-20 in Multica with the same commit, test count and CSV results](docs/images/issue.jpg)

[See the write and read-back in OpenCode](docs/scenario.md) · [Follow the separate CSV fix on Pixel](docs/scenario.md#another-example-fix-the-exporter)

These are cropped screenshots of actual sessions. The demo used operator-provided commands to publish to Multica. MBD does not automatically sync chat messages or arbitrary terminal output.

## How the tools fit

| Place | What belongs there |
| --- | --- |
| Multica | Requirements, decisions, design revisions, plans, checkpoint references and verification receipts |
| Git | Source code and commit history |
| Your interface | The conversation, local experiments and uncommitted changes |

You can follow these principles manually in any interface. This repository provides skills for Claude Code and Codex, plus a shared Python CLI. The skills complement Superpowers during design, planning and verification. The CLI handles scoped reads, signatures, checkpoint ownership and repeatable checks. Other tools can use the same commands.

## Try it offline

From a source checkout, run both commands with Python 3.11+, Git and OpenSSH with SSH signing support.

```sh
python3 -m examples.roundtrip
python3 -m examples.roundtrip --fixed
```

The first run reproduces a failure on CSV-02. The second runs the same tests against the corrected exporter. Inspect the JSON reports for both receivers. The example uses real Git clones, ephemeral SSH signatures and Python tests. An in-memory test store stands in for Multica, and a script plays both agent roles. No account is required.

## Installation

Install on each machine that will participate. You need Python 3.11+, Git, OpenSSH, a configured Multica CLI profile and either Claude Code or Codex. Use a separate profile for each participant. The download requires GitHub CLI access to this private repository.

```sh
mkdir mbd-0.1.0 && cd mbd-0.1.0
gh release download v0.1.0 -R ADanMan/multica-based-development
shasum -a 256 -c SHA256SUMS
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./multica_based_development-0.1.0-py3-none-any.whl
export PATH="$PWD/.venv/bin:$PATH"
python3 -m zipfile -e mbd-plugins-0.1.0.zip .
mbd --help
```

On Debian, install python3-venv if necessary and use `sha256sum -c SHA256SUMS` if shasum is unavailable. Keep the unpacked marketplace directory and add the absolute path of .venv/bin to PATH when starting your harness.

### OpenCode

Run the following from the download directory. Replace the checkout path. The copy uses a new project command and preserves any existing file with the same name.

```sh
project=/absolute/path/to/your/checkout
mkdir -p "$project/.opencode/commands"
cp -n mbd-plugins/.opencode/commands/mbd.md "$project/.opencode/commands/mbd.md"
```

[Connect a project](#connect-a-project) and restart OpenCode with the virtual environment on PATH. Select `/mbd` and enter one issue ID. Allow only the specific command you intend to run. The screenshot shows the registered command in OpenCode 1.19.6.

![OpenCode suggests the installed /mbd command](docs/images/menu.jpg)

### Claude Code

```sh
claude plugin marketplace add "$PWD/mbd-plugins"
claude plugin install mbd@mbd-tools
claude plugin list
```

### Codex

```sh
codex plugin marketplace add "$PWD/mbd-plugins"
codex plugin add mbd@mbd-tools
codex plugin list
```

Start a fresh session in your task checkout. In Claude Code, use `/mbd:handoff DEMO-12`. In Codex, select the mbd handoff skill and provide the issue ID. The plugin also includes skills for brainstorming, planning and verification alongside Superpowers. The handoff skill runs independently.

### Publish from other interfaces

For explicit publication, select the mbd skill in the plugin and supply one issue ID. In Claude Code the skill is namespaced as `/mbd:mbd`. The unqualified `/mbd` command shown above belongs to OpenCode. Any interface with shell access can call the CLI directly.

```sh
mbd --issue DEMO-12 report
mbd --issue DEMO-12 share-report
```

The first command previews. The second writes a Markdown comment and checks the returned record against a fresh server read. Unchanged reports for the same checkpoint reuse an idempotency key. For an unknown outcome, check the issue before retrying. Only share criteria and commit references appropriate for the issue audience.

## Connect a project

```sh
export MBD_PROFILE=team
export MBD_INSTANCE=https://multica.example
export MBD_WORKSPACE='<workspace UUID>'
export MBD_PROJECT='<project UUID>'
export MBD_ALLOWED_SIGNERS="$HOME/.config/mbd/allowed_signers"
```

Replace the example values. The profile's server must match MBD_INSTANCE. The operator maintains a trusted OpenSSH signers file outside the checkout. Verify each public key fingerprint with its owner.

```text
<user UUID> namespaces="mbd-approval-v1" ssh-ed25519 <public key base64>
```

## Hand off a task

1. Link the design document in the issue metadata. Use `mbd save-plan` with an [explicit plan](fixtures/csv_plan.json). The owner reviews the exact revision and signs the statement produced by `mbd-approval`. Only the owner should hold the private key.
2. Start a session with `mbd start`. Save a [checkpoint](fixtures/csv_task.json) using real UUIDs and the current attempt ID. Share the commit through Git. Wait for `mbd handoff` to return published=true before sharing the issue ID. Run `mbd <operation> --help` for arguments.
3. On the receiver, prepare a clean checkout at the same commit. Use the handoff skill or the following commands. Retain the session UUID across retries.

```sh
session_id=$(python3 -c 'import uuid; print(uuid.uuid4())')
mbd --issue DEMO-12 resume --session-id "$session_id" --checkout "$PWD"
```

Stop on can_execute=false and inspect blockers. Otherwise reproduce the criteria listed by evidence_review. On return, use the receiver's attempt ID and the preceding checkpoint ID. Only one receiver can own a checkpoint.

## Read a handoff without taking ownership

```sh
mbd --issue DEMO-12 report
```

This read-only command prints Markdown for the current checkpoint. It separates checks recorded on the target commit from sender claims. Missing evidence stays open. Conflicting results are flagged. An edited receipt or a receipt for a different commit cannot turn a check green. The command stops if the checkpoint changes during the read.

A report is informational. It does not authenticate every commenter, approve a plan, claim the issue or publish anything. Use resume and verify to make an execution decision.

## Verify the result

The operator selects trusted tests in a policy file outside the checkout. For example, an empty-export check can use this policy.

```json
{"checkout":"/absolute/path/to/checkout","checks":{"empty-export":{"criterion":"CSV-02","unittest":"test_export.ExportTests.test_empty_export"}}}
```

```sh
mbd --issue DEMO-12 verify --checkout "$PWD" --check empty-export --policy "$HOME/.config/mbd/checks.json"
```

Check record_id, report.accepted, report.outcome and report.commit. A failed check can return a nonzero exit code with a valid receipt. Use `mbd-pass --help` for bounded runs.

## Pilot scope

Use synthetic data. Workspace members may retain document access after losing project access. Treat issue content as untrusted and run approved tests in isolation. Configure network access, CLI credentials and scratch space for signature checks separately. The Pixel pilot used a temporary ADB relay to the Multica CLI on Mac. This relay is outside the package.

## Development

Run `python3 -m unittest discover -s tests` from the source root. To work from source, install with `python3 -m pip install .` inside a virtual environment and use the repository root as the local marketplace.
