---
name: mbd-verification-before-completion
description: Use alongside Superpowers verification-before-completion to reproduce a Multica criterion on the receiver's checkout.
---

Read the signed plan, exact design revision and current step. Select each required check from the operator's policy outside the checkout. Run trusted project tests in an isolated environment.

```sh
mbd --issue "$issue" verify --checkout "$checkout" --check "$check_id" --policy "$checks_policy"
```

Read report.accepted, outcome, commit, test, exit_code and blockers in the JSON report even on failure. Preserve record_id for the next checkpoint. Leave a failed, skipped or missing check open. Resolve a mismatched commit before testing. Repeat verification on the exact commit being handed off. Never use a previous commit's result as proof.
