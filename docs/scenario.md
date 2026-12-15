# A CSV fix across two devices

An empty selection should still export a header row. The importer needs column names even when a filter matches no records.

## 1. Start with one issue

We created **Keep column headers in empty CSV exports** in a private Multica project. The operator ran MBD start and context on the Mac and passed the resulting English brief and a Git bundle to a Pixel 8 Pro. The brief specified two checks, column order and empty exports.

## 2. Fix the bug on Pixel

Codex ran both tests in Debian. The populated export passed. The empty export returned an empty string instead of `b,a\r\n`. Codex changed only the exporter. Both tests then passed.

```diff
-    if records:
-        writer.writeheader()
-        writer.writerows(records)
+    writer.writeheader()
+    writer.writerows(records)
```

The screenshot shows a separate read-only Codex verification on the phone after the fix.

<img src="images/pixel.png" width="460" alt="Codex verifies the CSV fix in Debian on a physical Pixel 8 Pro">

## 3. Check the same commit on a Mac

The operator transferred a Git bundle back to the Mac. Claude Code ran both tests in a fresh clone of the same commit using a local Qwen model. The working tree stayed clean. The operator compared the results and updated the issue description through Multica CLI. The screenshot below shows the actual saved issue. The table is a human-readable summary, not an automatic MBD dashboard.

![The saved Multica issue with test results on both machines](images/multica.jpg)

The commit in these screenshots belongs to the standalone CSV example. The plugin repository contains the [original exporter](../examples/csv/export.py), [tests](../examples/csv/test_export.py) and [corrected exporter](../examples/fixed_export.py).

## What the plugin handles

The screenshot walkthrough is a supervised bug fix. It includes a manual transfer of the brief and code. We tested the signed handoff separately. On a synthetic issue, Claude Code on Mac published a checkpoint, Codex on Pixel resumed by issue ID, and a fresh Claude Code session received the return handoff. Both sides independently identified the failing test. The pilot used a temporary ADB relay to Multica CLI on Mac. MBD, Git and the tests ran on each device.

To reproduce the two outcomes without accounts, run the following commands in the source checkout.

```sh
python3 -m examples.roundtrip
python3 -m examples.roundtrip --fixed
```

Look for CSV-02 in each receiver's JSON report. The first run records failed and accepted=false. The second records passed and accepted=true. Each run creates fresh Git clones and an ephemeral test signer. It does not update the live issue.
