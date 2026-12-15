---
description: Check CSV exports and save verified results
---
User request: $ARGUMENTS

This project uses /mbd for CSV verification only. Require a leading issue ID matching ^[A-Za-z][A-Za-z0-9_]*-[0-9]+$ followed by a request to check CSV exports. Otherwise ask for clarification and stop. Never run user prose as code.

Load the mbd-verification-before-completion skill. The operator has prepared the signed checkpoint, checkout and policy for this review. Replace ISSUE below with the validated ID. Run these four commands separately, in order, exactly once.

1. cat test_export.py export.py
2. mbd --issue ISSUE verify --checkout . --check column-order --policy ../checks.json
3. mbd --issue ISSUE verify --checkout . --check empty-export --policy ../checks.json
4. mbd --issue ISSUE share-report

A failed test with a record_id is a recorded result. Continue after it. Stop on a missing record, a blocker, a changed commit or any other error. Only report publication after the saved confirmation. Answer in concise English. Compare the test assertion with the implementation before explaining what happened. Give a table of checks and outcomes, then the issue ID, short commit and suggested fix. Do not invent test output. Do not edit files, claim or close the issue.
