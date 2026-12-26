# Release notes

## Phase 13 | 26 December 2026

- Made navigation, the test ledger and invoice audits accessible on narrow screens. Added first-run instructions and section titles.
- Refreshed the [demo](docs/demo.md) with an isolated recording and screenshots of submission review, saved fields and dashboard history.
- Added browser checks at 360, 390 and 768 pixels. Human timing remains a separate study.


## 0.2.0 ? Local release candidate ? 25 December 2026

- Added optional local Qwen inference, opt-in hosted review and an audit log for AI requests. Unsupported category suggestions go to manual review.
- Expanded synthetic document coverage to eight layouts. The browser now validates each review label and value in the same visible row.
- Added automated execution time and operator decision time to the audit dialog and JSON download.
- Added an [isolated timing study](README.md#measure-operator-time-savings) and refreshed the [104-trial evaluation](docs/evaluation.md). WorkTwin verified 40 of 40 paired invoices and passed 24 of 24 safety cases. No unauthorized or extra writes were observed.

Finish existing approvals and stop the old servers before upgrading. Back up local artifacts, follow the native installation steps and rebuild the dashboard. The default launcher uses local rules. Model weights are optional and stay outside Git. Human time savings and hosted model performance remain unverified.

## 0.1.0 · Local MVP · 22 December 2026

The first local release candidate covers synthetic invoice entry from a browser demonstration through independent verification. It includes a native launcher, a loopback-only Compose configuration, a scripted walkthrough, operator approval screens, audit export, a reproducible evaluation and GitHub Actions checks.

### Upgrade from the two-terminal development setup

Finish active reviews and save or discard any unsaved demonstration. Stop both local servers. Back up artifacts before updating. Run the [native setup](README.md#native-installation) with the locked dependencies and start one launcher. Reusing the native project folder retains existing databases. Docker has a separate named volume and does not import native data.

### Evidence and open work

The [benchmark](docs/evaluation.md) compares 40 paired inputs and 24 additional safety trials. The scripted traces and decisions do not substitute for a human usability study. The hosted ordering adapter is optional and live inference has not been benchmarked. The manual time-saving target remains open.

### Intended deployment

Use a single local operator and synthetic data. Hosted multi-user deployment, real accounting integrations, autonomous payments and desktop capture inside Docker are outside this release.
