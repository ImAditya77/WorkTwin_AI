# WorkTwin AI

Phase 1 provides a searchable synthetic PDF library and a separate local test ledger. Use only synthetic data. The portal simulates an operator session. It has no real authentication. Demonstration capture, AI, automation policy, durable approvals and run audits are later milestones.

## Run on Windows

From the repository root, start these commands in separate PowerShell terminals after setup. The current workspace is already set up.

```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --port 8000
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.mock_portal.main:create_app --factory --port 8001
```

Open [Invoice library](http://127.0.0.1:8000), select a sample, and open the [test portal](http://127.0.0.1:8001). Enter the fields manually and review. Use Edit to revise, Reject or Cancel to discard, or Approve and submit to save. Open All invoices to inspect the saved record. Stop each server with Ctrl+C.

Only approved records persist in artifacts/portal.sqlite. Pending drafts are in memory and expire on restart. Amounts use exact two-decimal equality. Vendor and invoice number uniqueness ignores case and repeated whitespace.

## Fresh setup

Use Python 3.12, uv and Node 22.18 with npm. Vite uses the WebAssembly build of Rollup for Windows compatibility.

```powershell
uv sync --locked --python 3.12
.\.venv\Scripts\python.exe -m playwright install chromium --only-shell
.\.venv\Scripts\python.exe -m scripts.generate
Push-Location apps/web
npm.cmd ci
npm.cmd run build
Pop-Location
```

Generation replaces the numbered sample PDFs and evaluation labels. The library serves 160 development documents. The fifth template contributes 40 held-out documents. Keep data/evaluation/labels.json outside the application and browser.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=artifacts/test-$([guid]::NewGuid())
.\.venv\Scripts\ruff.exe check apps scripts tests worktwin
```

The fixed Playwright test uses a temporary ledger and known synthetic input. It simulates the operator decision for testing and compares the read-only saved record with the fixture. This measures portal behavior only. See the [requirements](docs/mvp-requirements.md) and [technical plan](docs/technical-plan.md) for the full evaluation scope.
