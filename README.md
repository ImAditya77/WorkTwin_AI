# WorkTwin AI

The local workspace provides a synthetic PDF library, a separate test ledger and a consent-based demonstration recorder. Use only synthetic data. The portal simulates a single operator and has no real authentication. Keep both servers bound to loopback. AI workflow generation, automation policy, durable approvals and run audits are later milestones.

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

## Record a demonstration

Use one dashboard server process, the ledger on port 8001, and installed Google Chrome. The test suite uses Playwright headless Chromium.

1. Open a sample in the library and keep the PDF handy. Go to [Demonstrations](http://127.0.0.1:8000/#record), read the notice, tick consent and start recording.
2. Use only the new Chrome window. Click New invoice, fill the form and review it. Tab out of each field to commit the change. You can stop at review or explicitly approve a simulated submission. A submitted ledger record survives discarding the recording.
3. Stop in the dashboard or close the recording window. Closing the dashboard alone does not stop the separate recorder. It stops after ten minutes or 200 events.
4. Inspect steps individually or play the timeline. Playback never submits anything. Checkpoints show page entry, with dynamic regions hidden. Fast navigation can skip a checkpoint. Each trace has at most 12 images.
5. Discard to clear the in-memory trace, or save a local JSON file under artifacts/demonstrations. Reopen a saved trace from the dashboard. Saved files remain until manually deleted. Restarting the dashboard server clears unsaved traces.

The recorder accepts known portal routes and collects timestamps, page names, recognized button and link actions, field identifiers, roles and labels. It omits typed values, raw HTML, URL parameters, hidden IDs and credentials. Screenshot masking is specific to the supplied test ledger. Recheck it before changing portal markup. No model or remote storage is used.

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

Build the frontend before running tests. The baseline uses a temporary ledger and known synthetic input. It simulates the operator decision for testing and compares the read-only saved record with the fixture. Recorder tests cover consent, scope, masking, lifecycle and playback. See the [requirements](docs/mvp-requirements.md) and [technical plan](docs/technical-plan.md) for the full evaluation scope.
