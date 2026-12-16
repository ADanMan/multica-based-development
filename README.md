# Multica-based Development

**Ask in your coding tool. Keep the work in Multica.**

MBD is a plugin with five skills for Claude Code and Codex. Its Python CLI also works from OpenCode. A teammate can pick up an issue with the design, plan, commit and test results, even if they never saw your chat.

[Install](#installation) · [Walk through the screenshots](docs/scenario.md) · [Try it offline](#try-it-offline) · [Explore the five skills](#one-plugin-five-skills)

## One request in OpenCode, one shared issue in Multica

We put the two [v0.2.0 release packages](https://github.com/ADanMan/multica-based-development/releases/tag/v0.2.0) and their checksum file in a folder. With the project already connected, this was the entire request.

![OpenCode prompt — /mbd Check both release downloads against SHA256SUMS. Do they match?](docs/images/prompt.png)

**1 · The agent creates MSPD-25.** It turns the question into a title, goal and acceptance criteria. Multica returns the ID.

![OpenCode confirms the new Multica issue MSPD-25](docs/images/created.png)

**2 · The agent checks the files.** Both the plugin ZIP and the Python wheel match. OpenCode shows the two results and confirms it saved a note.

![OpenCode runs shasum on the v0.2.0 downloads and reports both OK](docs/images/checked.png)

**3 · A teammate opens Multica.** The same issue holds the original goal and the result. The agent wrote both during this run without a second prompt.

![Multica issue MSPD-25 with its title and acceptance criteria](docs/images/issue.jpg)
![The saved work note lists the goal, decisions, files, checks, blockers and next step](docs/images/note.jpg)

[Follow the full run](docs/scenario.md) · [Reproduce the check](docs/scenario.md#try-it-with-the-release-files) · [Connect your project](#connect-a-project)

## Continue in another session

Use the ID your agent returned. A teammate could follow up with this request.

```text
/mbd MSPD-25 Which files did we check, and how can I repeat the check?
```

| Input after the shortcut | What happens |
| --- | --- |
| A request | Create an issue in the configured project, do the work and save a note. |
| An issue ID followed by a request | Read that issue and its five most recent MBD notes. Continue there. |
| Only an issue ID | Publish the previous verification report. This legacy operation requires an existing checkpoint. |

Use `/mbd:mbd` in Claude Code. In Codex type `$`, select the plugin skill **mbd:mbd** and add the same request. The harness chooses tools and asks for permissions as usual. The project configuration selects the destination. No CSV policy or signed checkpoint is needed for ordinary tasks.

Each work note covers the goal, decisions, changes, checks, blockers and next action. The agent should include the actual answer, files or deliverables a teammate needs. Notes leave issue status unchanged. They do not replace formal approvals, signed handoffs or independent checks.

**What gets shared.** The skill asks the agent for concise summaries. The CLI rejects some common credential patterns, personal paths and addresses. This filter cannot guarantee privacy. Use a project with an appropriate audience, review sensitive summaries and avoid pasting private data into requests. Only use trusted checkouts. An interrupted agent can leave an issue without a final note. There is no background chat recorder.

[CLI commands and recovery](docs/work.md) · [Five skills](#one-plugin-five-skills)

## One plugin, five skills

| When you need to… | Skill | What the next person gets |
| --- | --- | --- |
| Define the problem | [mbd-brainstorming](plugins/mbd/skills/mbd-brainstorming/SKILL.md) | Design and acceptance criteria |
| Agree on the work | [mbd-writing-plans](plugins/mbd/skills/mbd-writing-plans/SKILL.md) | A plan linked to a specific design revision |
| Switch tools or machines | [handoff](plugins/mbd/skills/handoff/SKILL.md) | Git checkpoint, blockers and next action |
| Check a result | [mbd-verification-before-completion](plugins/mbd/skills/mbd-verification-before-completion/SKILL.md) | Fresh test evidence for the checkpoint |
| Start or continue a task | [mbd](plugins/mbd/skills/mbd/SKILL.md) | A goal and verified work notes, or a checkpoint report |

## Five working principles

1. **Start from an issue.** Give the work a stable ID. Record the goal, constraints and acceptance criteria where the team can find them.
2. **Make decisions durable.** Link the exact design revision and the plan that was approved. If the design changes, revisit the affected work.
3. **Leave a checkpoint before switching tools.** Record the commit, what you tried, the remaining blocker and the next useful action. Share the code through Git.
4. **Resume by ID.** The next person or agent reads the issue, checks the plan and verifies the checkout. They should not need your previous chat.
5. **Bring evidence back.** Run the checks on the receiving machine. Record failures as well as successes. A successful handoff can still leave an open bug.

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

Install on each machine that will participate. You need Python 3.11+, Git, OpenSSH, a configured Multica CLI profile and Claude Code, Codex or OpenCode. Use a separate profile for each participant. Download from the [public release](https://github.com/ADanMan/multica-based-development/releases/tag/v0.2.0) or use GitHub CLI.

```sh
mkdir mbd-0.2.0 && cd mbd-0.2.0
gh release download v0.2.0 -R ADanMan/multica-based-development
shasum -a 256 -c SHA256SUMS
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./multica_based_development-0.2.0-py3-none-any.whl
export PATH="$PWD/.venv/bin:$PATH"
python3 -m zipfile -e mbd-plugins-0.2.0.zip .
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

[Connect a project](#connect-a-project) and restart OpenCode with the virtual environment on PATH. Select `/mbd` and describe the task. If you have an older command, review the diff and replace it manually. The copy above skips existing files. Allow only the specific command you intend to run. The [release walkthrough](docs/scenario.md) uses this command unchanged.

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

To publish only a checkpoint report, select the mbd skill in the plugin and supply one issue ID. In Claude Code the skill is namespaced as `/mbd:mbd`. The unqualified `/mbd` command shown above belongs to OpenCode. Any interface with shell access can call the CLI directly.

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

Replace the example values. The profile's server must match MBD_INSTANCE. Ordinary tasks use the first four variables. Signed workflows also require MBD_ALLOWED_SIGNERS. The operator maintains a trusted OpenSSH signers file outside the checkout. Verify each public key fingerprint with its owner.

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
