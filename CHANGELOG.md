# Release notes

## 0.1.0 · Local MVP · 22 December 2026

The first local release candidate covers synthetic invoice entry from a browser demonstration through independent verification. It includes a native launcher, a loopback-only Compose configuration, a scripted walkthrough, operator approval screens, audit export, a reproducible evaluation and GitHub Actions checks.

### Upgrade from the two-terminal development setup

Finish active reviews and save or discard any unsaved demonstration. Stop both local servers. Back up artifacts before updating. Run the [native setup](README.md#native-installation) with the locked dependencies and start one launcher. Reusing the native project folder retains existing databases. Docker has a separate named volume and does not import native data.

### Evidence and open work

The [benchmark](docs/evaluation.md) compares 40 paired inputs and 24 additional safety trials. The scripted traces and decisions do not substitute for a human usability study. The hosted ordering adapter is optional and live inference has not been benchmarked. The manual time-saving target remains open.

### Intended deployment

Use a single local operator and synthetic data. Hosted multi-user deployment, real accounting integrations, autonomous payments and desktop capture inside Docker are outside this release.
