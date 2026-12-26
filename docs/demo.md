# Demo guide

[Watch the walkthrough](walkthrough.webm) or follow the steps below in a fresh [local installation](../README.md#quick-start). The video shows a scripted operator and synthetic data. The recording script uses temporary ports, a fresh dashboard database and its own test ledger. It never approves a live workspace run.

## Five-minute rehearsal

1. **Show the source.** Open Invoice library. Pick a synthetic invoice. Explain that only development samples appear here.
2. **Show what the recorder learns.** In Demonstrations, choose Scripted sample and play the timeline. Show a masked form and the field identifiers. The scripted example uses WT-1002. On native installations create it with `uv run --locked python -m scripts.sample`, or record a live demonstration in Chrome with consent.
3. **Review the procedure.** Choose Create workflow and Generate draft. Inspect inferred fields and the mandatory approval step. Confirm review and approve the workflow. This only authorizes the procedure.
4. **Try a new invoice.** Select Run invoice and choose WT-1001 on an empty ledger. If it has already been saved, choose another unused invoice. Preview the fields, check totals and start the run.
5. **Show the decision.** At Review submission open the original PDF and compare the portal fields. Switching to Dashboard shows the pending item. Returning to the review never approves it. For the success path, check the confirmation box and approve one simulated submission.
6. **Show evidence.** Expand Verification evidence, inspect the matching values, and open Run history. The audit arrow shows field differences, decision timestamps and the execution timeline. Download JSON if needed.
7. **Try an exception.** Run the same vendor and invoice number again. The ledger flags the duplicate. Confirm that no second record was saved. The review panel links to the test ledger.
8. **Explain the evaluation.** Filter Evaluation by safety cases, then lost confirmation. The published 104 trials used a constrained synthetic portal and no hosted model. Do not infer manual time savings from this comparison.

## Verify the result

Compare the [review screen](review.png) with the [audit report](audit.png). After approval, check the invoice number in Test ledger and confirm that exactly one record exists. On a phone, open Run history and tap Audit on the invoice card. The table in the report scrolls horizontally for field comparison.

To check a hosted update, note a completed invoice number before deployment and reopen its audit and ledger entry afterwards. Leave any pending approval with the operator. For a demo without hosting credits, use the local launcher or the recorded video. Local and hosted databases are separate.

## Record a new walkthrough

After a native frontend build and Playwright installation, run `uv run --locked python -m scripts.walkthrough` from the repository root. It generates temporary synthetic data, uses the real UI in headless Chromium, and replaces the files `walkthrough.webm`, `dashboard.png`, `review.png` and `audit.png` in `artifacts/`. Review the files before copying them to `docs/`. No microphone, desktop recording, live invoice or external model is used.

## Troubleshooting

| Symptom | Action |
|---|---|
| Launcher reports a busy port | Finish the existing review, stop the prior launcher or both original server terminals, and run the launcher once. |
| Desktop capture unavailable | Use Scripted sample in Compose. Run natively with Chrome to record new demonstrations. |
| No approved workflow | Open Workflow Studio, generate a draft and complete the review. |
| Empty invoice library | Run the generator from the project root or rebuild the image. |
| A submission may already have succeeded | Check the saved record and use the read-only recheck. Do not submit again. |
| Tests cannot access the default temporary directory | Use the project-local unique pytest path in the README. |
| Container startup fails | Inspect `docker compose logs worktwin` and check the two host ports. Keep the named volume intact. |
