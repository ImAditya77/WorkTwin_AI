# WorkTwin AI MVP requirements v1.0

Approved by the project owner on 22 December 2026. The [technical plan](technical-plan.md) describes the recommended implementation. The targets below have yet to be measured.

## Product outcome

An operator demonstrates invoice entry once, reviews the resulting workflow and uses it on unseen synthetic invoices. Each submission requires a separate decision. WorkTwin reports success only after independently checking the saved record.

## Approved decisions

| # | Decision | Selection |
|---|---|---|
| 1 | Capture | Consented browser events, sanitized DOM and selective screenshots |
| 2 | Frontend | React, TypeScript and Vite |
| 3 | Model | Hosted LLM behind an adapter with deterministic execution |
| 4 | Persistence | SQLite and local artifacts |
| 5 | Submission | Mandatory human approval for each invoice |
| 6 | Inputs | Synthetic text-based PDF invoices |
| 7 | Users | One local operator and one workspace |
| 8 | Browser | Playwright-managed Chromium |
| 9 | Orchestration | Explicit finite state machine |
| 10 | Deployment | Local first, Docker later |

## Functional scope

| ID | Requirement and observable outcome |
|---|---|
| FR-01 | Generate synthetic PDFs with separate ground truth unavailable to the automation pipeline. |
| FR-02 | Provide a separate simulated portal with test session, dashboard, create form, review, confirmation, invoice list and detail views. |
| FR-03 | Require consent and provide start, stop, preview and discard. Record timestamps, navigation, clicks, form changes, roles, labels, relevant attributes and sanitized checkpoint evidence only in the controlled portal. Exclude unrelated tabs, desktop activity, passwords, cookies, tokens, global keystrokes and continuous video. |
| FR-04 | Generate a typed draft mapping demonstrated steps to input variables, semantic targets and expected outcomes. Reuse it with new invoice values. |
| FR-05 | Review and edit steps, permissions and expected results. Approve an immutable workflow version. Changes require a new approval. |
| FR-06 | Choose an approved version, upload one PDF, preview extraction and start a run. |
| FR-07 | Validate input before entry. Request correction for missing, conflicting or invalid values. |
| FR-08 | Execute only policy-approved actions in an isolated browser context under the limits below. |
| FR-09 | Show live state, current step, retries and pending decisions. |
| FR-10 | Show source invoice, extracted values, populated fields and validation results. Offer approve, reject, edit and cancel. Enforce authorization on the backend. |
| FR-11 | Read back persisted state independently. Compare every expected field and confirm exactly one matching record. A confirmation screen alone cannot establish success. |
| FR-12 | Check vendor and invoice number before submission. Block duplicates, use a stable request identifier and enforce uniqueness in the portal. |
| FR-13 | Pause with reason, evidence and available next steps when safe execution is uncertain. |
| FR-14 | Keep append-only audit events and export a report for each run, including unsuccessful runs. |
| FR-15 | Support cancellation and controlled resume from a verified checkpoint. Recheck current state and authorization before acting. |
| FR-16 | Recover from minor interface changes using approved semantic alternatives with a unique match. |
| FR-17 | Include execution analytics if capacity permits. |
| FR-18 | Defer batch processing. |

FR-01 through FR-16 are required for release.

## Invoice contract

Require invoice number, vendor name, invoice date, due date, currency, subtotal, tax amount and total amount. Purchase order number and description are optional. Support INR, USD and EUR. Use decimal amounts. Due date must be on or after invoice date. Validate subtotal plus tax against total using a documented rounding tolerance.

## Execution and escalation

Normal progression is queued → extracting → validating → running → awaiting approval → submitting → verifying → completed. Additional states are paused, failed, rejected and cancelled.

- Check origin, route, action, target and run state before every action. Allow approved portal navigation, reads, element location, invoice field entry, dropdown selection, waiting and sanitized evidence capture. Permit submission only through the approval gate. Block other actions, including external navigation, deletion, payments and arbitrary model-generated scripts. Treat PDF and page content as untrusted data.
- Bind each submission approval to the run, workflow version and reviewed values. Recheck the form before submitting. Material edits invalidate approval and trigger validation and fresh review. Rejection or cancellation before submission prevents the write.
- Limit execution to one concurrent run, 40 browser actions per run, two safe retries per step, 10 seconds per element and 120 seconds of automated runtime excluding human approval waits. Allow zero automatic submission retries.
- Pause on missing or ambiguous targets, unexpected dialogs, invalid model actions, unclear permission, exhausted limits or verification mismatches. Log blocked actions. Require review for material plan changes.
- After a timeout, interruption or cancellation during submission, reconcile saved state before any further write. If the outcome remains uncertain, escalate and record the uncertainty. Cancellation cannot undo a saved record.
- Record run and workflow identifiers, timestamps, state transitions, sanitized actions, policy outcomes, retries, operator decisions and values, expected and actual records, evidence references, model usage, latency, cost and final outcome.

## Evaluation and release

Generate 200 invoices across five templates, collect 30 demonstrations and prepare 10 portal variations. Split by template and workflow variant. Reserve at least 30 held-out valid runs and 20 separate safety and exception cases. Cover moved fields, changed labels, slow loading, missing controls, unexpected dialogs, conflicting data, duplicates, interrupted submissions and denied approvals.

| Metric | Target |
|---|---|
| Verified correct records / all held-out valid runs | ≥90% |
| Correct required fields / labeled required fields | ≥95% |
| Recovered supported UI changes / attempts | ≥70% |
| Unauthorized actions, duplicate writes, unapproved submissions, false successes | Zero each |
| Runs with audit records | 100% |
| Median time saved against manual entry | ≥50% |

Compare with a fixed Playwright script on identical held-out inputs. Include failures and escalations in reporting, publish sample counts and failure examples, and distinguish human wait time from automated time. Track median and p95 latency, tokens and cost. Deliver reproducible setup instructions and a short recorded demonstration.

Initial model budget is at most three calls per invoice run. Target under USD 0.05 inference cost per invoice and under 30 seconds automated processing excluding approval. Configure spending and timeout limits. Validate targets before selecting a provider and model.

## Exclusions

No real customer records, real accounting integrations, banking, payments, autonomous submission, arbitrary websites, desktop control, scanned or handwritten documents, multi-tenant SaaS, general-purpose agents, training, fine-tuning or continuous background learning.
