# WorkTwin AI technical plan

Implementation recommendations for the [approved MVP](mvp-requirements.md). Paths below describe the proposed monorepo. Dependencies and versions remain uninstalled.

## Application boundaries

| Proposed path | Responsibility |
|---|---|
| apps/web/ | React dashboard, demonstration recorder controls, workflow studio, workflow library, new run, live execution and run history |
| apps/api/ | FastAPI control plane for uploads, workflow approval, run creation, status, approval, cancellation, reports and Server-Sent Events |
| apps/mock_portal/ | Separate local portal with its own SQLite database, synthetic fixtures, controlled UI changes and read-only verification |
| worktwin/capture/, extraction/, perception/ | Redact recorded events, parse PDF text and resolve semantic browser targets |
| worktwin/models/, planner/, schemas/, workflows/ | Provider adapters, typed proposals, schema validation and version management |
| worktwin/orchestrator/, policy/, approvals/ | State transitions, checkpoints, limits and authorization |
| worktwin/executor/, verifier/, recovery/ | Browser actions, independent read-back and safe recovery |
| worktwin/persistence/, audit/, config/ | Repositories, event history, reports and settings |
| data/ | Synthetic invoices, sanitized demonstrations and isolated evaluation fixtures |
| artifacts/ | Local screenshots, traces and reports |
| tests/ | Unit, integration, end-to-end, safety and evaluation suites |
| scripts/, migrations/, docs/, infra/ | Dataset generation, benchmarks, database changes, documentation and eventual deployment |

Use a root pyproject.toml, README, .gitignore and .env.example with variable names only. Keep credentials, databases, captures, local artifacts and model weights out of version control.

## Data flow and trust boundaries

1. Capture the portal session with consent. Convert redacted events into a parameterized draft. Use local PDF text extraction first and request structured interpretation when needed.
2. Validate proposals against typed schemas and deterministic policy. The model cannot approve steps, invoke the browser or change permissions.
3. Store approved workflow versions and checkpoint each run. Stream status to the dashboard. Persist decisions independently of the browser session.
4. Use a fresh Chromium context per run. Write through the portal UI only. Keep verification read-only and separate from execution. Never expose evaluation answers to either component.
5. If confirmation is lost, query persisted state by stable request identifier and business key. Complete only on one matching saved record with all expected values. Escalate absent, inconsistent or ambiguous evidence without automatic resubmission.

Store users, workspace identifiers, demonstrations, workflows, immutable versions, invoices, runs, steps, approvals, verification results, append-only audit events, artifact references and model usage in the control database. Retain local artifact references separately from file contents. Design migrations for a later PostgreSQL transition.

## Recommended dependencies

| Layer | Choices |
|---|---|
| Runtime and package management | Python 3.12 with uv, Node.js with npm |
| API and contracts | fastapi, uvicorn, pydantic, pydantic-settings, python-multipart, httpx |
| Browser and portal | playwright with Chromium, jinja2 |
| Data and logging | sqlalchemy, alembic, structlog |
| Synthetic documents and extraction | reportlab, faker, pdfplumber |
| Model | One hosted provider SDK selected after benchmarking accuracy, latency and cost |
| Web | react, react-dom, typescript, vite, react-router-dom, @tanstack/react-query |
| UI and forms | tailwindcss, shadcn/ui, lucide-react, react-hook-form, zod, recharts for analytics |
| Python quality | pytest, pytest-asyncio, pytest-cov, ruff, mypy |
| Web quality | vitest, @testing-library/react, @playwright/test, ESLint, Prettier |

Verify compatibility and lock versions during setup. Defer Redis, Celery, vector retrieval, orchestration frameworks, OCR, local model runtimes and multi-agent tooling. Add Docker and GitHub Actions after the local end-to-end flow stabilizes.

## Proposed 90-day sequence

| Days | Exit criterion |
|---|---|
| 1–10 | Generate labeled fixtures and exercise the mock portal with a fixed browser script. |
| 11–20 | Capture, sanitize, preview and discard a demonstration. |
| 21–35 | Extract invoices and generate an approvable workflow with reusable variables. |
| 36–50 | Enforce policy, checkpoints and submission authorization in the executor. |
| 51–60 | Verify saved records and test ambiguity, duplicates and lost confirmations. |
| 61–72 | Complete dashboard, review, exception handling and audit screens. |
| 73–83 | Run the held-out benchmark and safety regressions. |
| 84–90 | Package setup instructions, results, failure examples and recorded demo. |
