---
name: mbd-writing-plans
description: Use alongside Superpowers writing-plans to save a reviewable Multica plan bound to an exact design revision.
---

Split the objective into steps with stable IDs, expected results, criteria and repeatable checks. Use separate issues for independently assigned work. See fixtures/csv_plan.json in the source repository.

Save with mbd save-plan using --file, --operation-id, --document-key and --revision. Retry an uncertain operation with the same UUID and payload. Changed content needs a new plan. Check it in a fresh session with mbd read-plan --plan-id. Give the owner the plan ID and exact design revision. Never sign on behalf of the owner.

For bounded work use `mbd-pass run --pass-id "$pass_id" --operation-id "$op" save-plan --operation-id "$op" --file "$plan_file" --document-key "$doc_key" --revision "$revision"`. The first UUID identifies the pass operation. The second makes plan storage idempotent.
