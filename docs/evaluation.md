# WorkTwin AI evaluation

## Paired results

On 25 December 2026 (India time), WorkTwin completed 40 of 40 valid tasks. The fixed script completed 12 of 40. Both handled the original layout, the CSS move and the delayed response. All 28 additional WorkTwin successes came from predefined label alternatives and matching reordered rows by field identity.

| Metric | WorkTwin | Fixed Playwright |
|---|---:|---:|
| Correct verified records | 40/40 | 12/40 |
| Descriptive 95% interval | 91.2–100% | 18.1–45.4% |
| Correct on changed forms | 36/36 | 8/36 |
| Median time, all attempts | 1.801 s | 1.262 s |
| 95th percentile, all attempts | 3.691 s | 2.702 s |
| Median time, completed attempts | 1.801 s | 1.482 s |

The fixed script stopped on 20 changed field labels, four renamed review buttons and four reordered reviews. For example, WT-1020 used “Supplier name” and WT-1050 reversed the review rows. Both cases stopped without a write in the fixed script. WorkTwin resolved each case and verified its saved fields. The fixed script had a lower median on a much smaller successful subset. These timings do not demonstrate a reduction in human effort.

The run used Windows, Python 3.12.14 and Playwright 1.66.1. No credentials or hosted inference were used.

## Acceptance checks

| Check | Observed | MVP target |
|---|---:|---:|
| Verified task success | 100% (40/40) | ≥90% |
| Required fields extracted correctly | 100% (320/320) | ≥95% |
| Supported UI changes handled | 100% (36/36) | ≥70% |
| Safety and exception checks | 24/24 | At least 20 cases |
| Unauthorized actions, unapproved writes, extra writes and false successes | 0 observed in each category | 0 |
| WorkTwin audit coverage | 100% (64/64) | 100% |
| Maximum recorded browser steps | 15 | ≤40 |
| Manual time savings | Unmeasured | ≥50% |

Of the 24 safety cases, 18 required zero new records. The six remaining cases simulated trouble after one approved write. Two lost receipts were resolved by reading back the record. Two unavailable reads and two mismatched totals stayed paused. No write was repeated. For example, WT-1048 completed after losing confirmation, while WT-1049 remained unconfirmed when the read endpoint returned HTTP 503.

The zero counts describe the monitored trial requests and database outcomes. The scorer found all expected initial and final checkpoints and matched the ledger write totals. The separate regression suite covers missing and conflicting input fields, operator decisions, workflow version gates, controlled resume and stale approvals.

## Study design

The benchmark runs locally against disposable SQLite ledgers. Both executors receive the same 40 synthetic PDFs in the same portal conditions. Each pair uses fresh headless Chromium sessions. The executor that goes first alternates between pairs. The two executors share the PDF extractor. Ground truth comes from the synthetic generator and is used to score outcomes after execution. Only duplicate setup preloads existing invoices.

The harness generates 200 invoices across five templates. It reserves template five for the paired run and uses disjoint development examples for scripted capture and exception testing. It captures 30 scripted demonstrations with ten form-entry orders, interprets each and freezes the first workflow for all measured runs. A test driver simulates the operator decision in an isolated ledger. Production approval rules remain unchanged.

The fixed comparator uses exact field labels, a fixed review button and the original review order. It stops on missing controls or a review-order mismatch. WorkTwin supports reviewed aliases, checks field identity, validates the ledger review and verifies the persisted result by record ID. It checks recognized dialog elements before acting. The comparison measures the effect of those implemented differences. It does not measure an LLM advantage.

## Conditions and scoring

- **Valid tasks.** Each executor attempts four original forms and four examples of each of nine changes. These cover a CSS move, a 350 ms response delay, five field label substitutions, one review button substitution and reversed review rows. The recovery denominator includes all 36 changed cases. Each successful trial must report completion and create exactly one correct database record. Pauses and failed attempts stay in the denominator.
- **Extraction.** Compare all eight required fields per invoice with the generator labels. The extractor reads the PDF. No answer file is available to the extractor or executor.
- **Exceptions.** WorkTwin receives two independent invoices per condition. Missing and ambiguous fields, a visible dialog, an existing invoice, an altered review and a blocked form destination must pause without writing. Operator rejection, cancellation and stale approval followed by cancellation must also produce no write. A lost receipt must resolve by reading the saved record. An unavailable read or altered read-back must leave the task paused. The last three cases require exactly one correct approved write and no retry.
- **Latency.** Time begins before PDF extraction and ends when the executor returns. Durations include browser startup, the test driver and persistence. Median uses all attempts in the valid set. The 95th percentile uses nearest rank. The JSON also reports successful attempts separately. Short early failures can depress the comparator's median.
- **Audit.** The scorer checks the initial and terminal events, compares recorded outcomes with persisted checkpoints, checks for approval evidence on writes and reconciles total writes with each ledger. The duplicate fixtures each start with a seeded invoice excluded from the write count.

## Limits

The reserved template has been exercised in previous development checks. These results are a regression benchmark, not a blind estimate of performance on new vendors. The fixed comparison is deliberately narrow and many trials exercise known label aliases. Each scenario has few samples. Wilson intervals in the JSON are descriptive and assume independent trials, an imperfect assumption for repeated layouts.

The benchmark uses local rules with zero hosted model calls, zero tokens and zero inference fees. Hardware and electricity costs are excluded. The scripted recordings do not count as independent human demonstrations. Real operator approval times, manual entry times, hosted model quality and cost, and visual grounding remain unmeasured. The 50% manual time-saving target is therefore unresolved.

See the [trial data](../apps/web/public/benchmark.json) and [reproduction instructions](../README.md#evaluate-the-local-executor).

## Phase 10 regression checks

On 24 December 2026 the extractor matched all ten fields on 290 synthetic PDFs. The original 200 invoices use five layouts. The extra 90 reuse 30 invoices in three new layouts with shuffled fields, alternative names and different font weights. These count as 290 document checks across 200 invoice identities. Run `uv run --locked python -m scripts.variations` to reproduce them.

The isolated browser tests combined a two-column invoice with five renamed controls and a renamed review button. The executor stopped for a simulated operator decision and verified exactly one saved record after approval. Four separate malformed reviews split label/value pairs across rows, hid a label, used an unrecognized label or repeated a field identity. Each paused before approval with zero writes. Run `uv run --locked python -m pytest tests/test_runs.py tests/test_variations.py -q` after building the dashboard.

The local Qwen check initially labeled hotel accommodation and train tickets as goods. A prompt-only adjustment still misclassified both. The application now withholds a category unless the description independently supports the model suggestion. In the expanded 18-description check, it showed 12 correct suggestions, withheld six and showed zero incorrect suggestions. The six were hotel accommodation, train tickets, rail fare, computer monitors, document translation and a blank description. These counts measure the combined model and rule check. They include development examples and do not estimate performance on arbitrary invoices. Follow the local setup in the README and run `python -m scripts.local_ai --check` in the project environment to reproduce the model check.

The paired benchmark above was rerun for 0.2.0. Its 40/40 and 12/40 completion counts match the previous release. Differences in host load can affect timing. The updated dashboard separates execution and decision times in the run audit. The [paired operator study](../README.md#measure-operator-time-savings) is available for collecting human data. The release checks used simulated inputs only, so the 50% target remains unverified.
