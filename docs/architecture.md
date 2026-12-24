# Architecture and operating boundaries

WorkTwin AI 0.2.0 runs on one computer with one operator, one dashboard worker and a separate simulated ledger. The same Python launcher starts two ASGI servers. Native mode binds loopback directly. Docker runs both services in one container and publishes only host loopback ports.

```mermaid
flowchart TD
    UI["React dashboard · 8000"] --> API["FastAPI control plane"]
    API --> Capture["Consented Chrome recorder"]
    Capture --> Demo["Sanitized demonstration JSON"]
    Demo --> Plan["Rules and optional local or hosted AI ordering"]
    Plan --> Review["Workflow review and approval"]
    Review --> Versions[("Workflow versions")]
    API --> Parse["PDF extraction and validation"]
    Parse --> Run["Run coordinator"]
    Versions --> Run
    Run --> Worker["Isolated Playwright context"]
    Worker --> Portal["Test ledger · 8001"]
    Portal --> Records[("Ledger records")]
    Run --> Approval["Per-invoice decision"]
    Approval --> Worker
    Run --> Check["Read-only verifier"]
    Check --> Portal
    Run --> Log[("Run snapshots and PDFs")]
    Log --> UI
```

## Runtime responsibilities

| Component | Responsibilities |
|---|---|
| apps/web | React, TypeScript and Vite. Dashboard, capture review, workflow versions, live approval, audit and evaluation views |
| apps/api | FastAPI routes, input contracts, event streaming, workflow persistence and audit projections |
| apps/mock_portal | Jinja form, review and decision pages, unique vendor and invoice key, independent record lookup |
| worktwin/capture | Dedicated Chrome context, approved portal routes, semantic events and masked checkpoints |
| worktwin/extraction and schemas | PDF geometry, required fields, supported currency, dates and exact decimal totals |
| worktwin/planner | Collapse repeated changes, infer untouched controls and construct fixed policy steps |
| worktwin/orchestrator and executor | One active run, approval binding, dispatch checkpoint, browser and time limits |
| worktwin/recovery and verifier | Known alternative controls, mismatch evidence, safe resumption and read-only reconciliation |
| scripts | Launch, health checks, isolated walkthrough, generation, benchmark and scoring |

## What the operator approves

1. The operator consents to recording a dedicated portal window. Saved traces omit entered values. The optional scripted sample uses its own throwaway ledger.
2. An approved workflow fixes the name, field order, permissions and expected result. Edits create a new draft. Optional hosted inference can suggest a permutation of ten field names. The local model selects first or last edit order from the trace. An independent opt-in preview classifies the description and selects the payable field. The server checks that selection against the validated total. AI review has no write path to the invoice. The backend constructs the actions.
3. Each invoice requires a separate decision after the rendered review matches validated values. The worker rechecks the review, consumes the authorization and stores the draft ID before dispatch. This is also the saved record ID.
4. Verification reads the record by ID and compares all fields. The ledger enforces uniqueness on normalized vendor and invoice number. A missing confirmation does not justify a second write.

## Storage and recovery

| Relative path | Contents |
|---|---|
| artifacts/demonstrations | Explicitly saved masked traces and optional scripted sample |
| artifacts/workflows.sqlite | Drafts and approved versions with step snapshots |
| artifacts/runs.sqlite | Source PDFs, checkpoint snapshots, operator decisions and read-back evidence |
| artifacts/portal.sqlite | Submitted synthetic ledger records |
| data/synthetic_invoices/development | Generated PDFs visible to the dashboard |
| data/evaluation and data/synthetic_invoices/held-out | Test labels and reserved documents, outside the served sample directory |

The native launcher and Compose must not compete for ports. Stop a session before switching modes. Compose mounts a named volume at /opt/worktwin/artifacts. The test ledger's temporary review drafts and unsaved demonstrations exist only in memory. Stop services before copying storage. Back up the entire artifacts directory or volume together so run identifiers and ledger records remain consistent. Restoring an old backup cannot prove a submission failed.

At startup, an interrupted attempt pauses. Before dispatch, eligible recoveries revalidate the same source and approved workflow and require a new decision. Once dispatch is possible, recovery is limited to reading the reserved identifier. Approvals cannot be replayed. Use the exception panel for evidence and the source ledger for manual investigation.

## Scope and limitations

The intended boundary is a trusted local workstation with synthetic inputs. There are no user accounts, tenant isolation, encrypted application storage, automatic retention or tamper-proof logs. Backup copies, videos and exported reports can contain synthetic data. Keep real invoices, credentials and external accounts out of the workspace. Browser routing and screenshot masking are designed for the supplied portal. Revalidate both after changing it.

The supported workflow covers text PDFs from the five generator layouts, a fixed set of fields and reviewed label alternatives. OCR, arbitrary websites, payments and autonomous submission are outside the release. Benchmark measurements and limitations are in [Evaluation](evaluation.md).
