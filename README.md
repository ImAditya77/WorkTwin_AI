# WorkTwin AI

[![WorkTwin checks](https://github.com/ImAditya77/WorkTwin_AI/actions/workflows/ci.yml/badge.svg)](https://github.com/ImAditya77/WorkTwin_AI/actions/workflows/ci.yml)

WorkTwin turns one invoice-entry demonstration into a reusable browser workflow. An operator reviews the steps, checks a different synthetic invoice and authorizes one submission. The executor reads the saved ledger record before reporting success.

[Watch the walkthrough](https://raw.githubusercontent.com/ImAditya77/WorkTwin_AI/main/docs/walkthrough.webm) · [Demo guide](docs/demo.md) · [Architecture](docs/architecture.md) · [Evaluation](docs/evaluation.md) · [Release notes](CHANGELOG.md)

**Synthetic invoices and one operator only.** Native and Compose modes have no authentication. Keep both local ports on loopback. Never expose them to the internet or run multiple workers against one database.

[Open the hosted workspace](https://worktwinai-production.up.railway.app/) (operator sign-in required). For a public preview, see the [submission review](docs/review.png) and [audit comparison](docs/audit.png).

![Dashboard showing a verified synthetic run and its approved workflow](docs/dashboard.png)

For hosted access use the [Railway deployment guide](docs/cloud.md). The separate cloud entrypoint requires a password, HTTPS domain and persistent volume. It serves a fresh simulation and keeps the executor's ledger endpoint private.

## Quick start

Clone the repository and choose one installation mode. Run commands from the repository root.

```sh
git clone https://github.com/ImAditya77/WorkTwin_AI.git
cd WorkTwin_AI
```

### Docker Compose

Use Docker with Linux containers and Compose v2. The image includes the dashboard, the test ledger, generated PDFs and headless Chromium. First startup creates a scripted demonstration in a private temporary ledger. You still approve the workflow and each invoice yourself. Live Chrome capture requires the native installation.

```sh
docker compose up --build --wait --wait-timeout 150
docker compose exec -T worktwin python -m scripts.health
```

Open [Demonstrations](http://127.0.0.1:8000/#record) and select **Scripted sample**. Follow the [demo guide](docs/demo.md). Use `docker compose logs -f worktwin` to inspect startup and `docker compose down` to stop after active reviews finish. The named volume retains local state. Native and Compose sessions use separate storage.

### Native installation

Install Python 3.12, uv, Node 22.18 with npm and Google Chrome for desktop recording. The tested uv version is 0.14.0. Vite uses the WebAssembly build of Rollup for Windows compatibility. These commands work in PowerShell with npm.cmd. On Linux or macOS substitute npm for npm.cmd. On Linux add --with-deps to the Playwright installation if browser libraries are missing.

```powershell
uv sync --locked --python 3.12
uv run --locked playwright install --only-shell chromium
uv run --locked python -m scripts.generate
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run build
uv run --locked python -m scripts.launch
```

To rehearse without recording a demonstration, run `uv run --locked python -m scripts.sample` after generation. The sample is optional and does not authorize any submissions. For subsequent starts use only the launcher command. Once the launcher is running, use `uv run --locked python -m scripts.health` from a second terminal. Stop the launcher with Ctrl+C after completing active reviews.

Generation replaces the numbered sample PDFs and evaluation labels. The library serves 160 development documents. The fifth template contributes 40 held-out documents. Keep data/evaluation/labels.json outside the application and browser.

Run `uv run --locked python -m scripts.variations` to compare all ten fields on the original 200 documents and 90 shuffled variants. The command creates a fresh `artifacts/layout-check-*` directory with 90 extra PDFs for manual upload. They reuse existing invoice identities, so a second layout of an already saved invoice should trigger duplicate protection. The command leaves the library and ledger untouched.

The PDF reader accepts single-page synthetic text with the WorkTwin test header. It recognizes compact lines, stacked values and spaced columns. The [approved labels](worktwin/schemas/labels.py) also apply to portal controls and review rows. Case, spacing and a trailing colon may vary. Unknown or conflicting layouts require inspection. The final submission control still requires its exact approved name and value.

Open the [dashboard](http://127.0.0.1:8000), select a sample in the [invoice library](http://127.0.0.1:8000/#library), and open the [test portal](http://127.0.0.1:8001). Enter the fields manually and review. Use Edit to revise, Reject or Cancel to discard, or Approve and submit to save. Open All invoices to inspect the saved record.

Only approved records persist in artifacts/portal.sqlite. Pending drafts are in memory and expire on restart. Amounts use exact two-decimal equality. Vendor and invoice number uniqueness ignores case and repeated whitespace.

## Dashboard and run history

Dashboard counters use the latest checkpoint per run. Resuming a run or rechecking a saved record does not increase the run count. Verified counts completed runs only. The seven-day chart groups starts by local calendar date and uses current outcomes. The dashboard refreshes every five seconds. Selecting a metric opens filtered history.

- Open a pending approval to compare the invoice and portal fields in Run invoice. This link never approves a submission.
- The workflows panel opens the latest version of each workflow. Each history row links to the exact version used by that run.
- [Run history](http://127.0.0.1:8000/#history) supports status filters, pagination and search by invoice number, vendor, workflow name or run ID. Use the arrow in the Audit column to inspect the source PDF, field comparison, decisions, verification checks and event timeline. Download JSON for the structured report. Treat exported reports as local synthetic test data.
- When a previous server is still handling a review, the new frontend displays a latest-run view until the dashboard server is restarted. Finish the active review before restarting. Do not start a second executor on the same checkpoint database.

## Record a demonstration

Use one dashboard server process, the ledger on port 8001, and installed Google Chrome. The test suite uses Playwright headless Chromium.

1. Open a sample in the library and keep the PDF handy. Go to [Demonstrations](http://127.0.0.1:8000/#record), read the notice, tick consent and start recording.
2. Use only the new Chrome window. Click New invoice, fill the form and review it. Tab out of each field to commit the change. You can stop at review or explicitly approve a simulated submission. A submitted ledger record survives discarding the recording.
3. Stop in the dashboard or close the recording window. Closing the dashboard alone does not stop the separate recorder. It stops after ten minutes or 200 events.
4. Inspect steps individually or play the timeline. Playback never submits anything. Checkpoints show page entry, with dynamic regions hidden. Fast navigation can skip a checkpoint. Each trace has at most 12 images.
5. Discard to clear the in-memory trace, or save a local JSON file under artifacts/demonstrations. Reopen a saved trace from the dashboard. Saved files remain until manually deleted. Restarting the dashboard server clears unsaved traces.

The recorder accepts known portal routes and collects timestamps, page names, recognized button and link actions, field identifiers, roles and labels. It omits typed values, raw HTML, URL parameters, hidden IDs and credentials. Screenshot masking is specific to the supplied test ledger. Recheck it before changing portal markup. No model or remote storage is used.

## Draft and approve a workflow

1. Save a demonstration that starts a new invoice, changes fields and reaches Review invoice. Stop there or at the confirmation screen.
2. Open [Workflow studio](http://127.0.0.1:8000/#studio). Choose the recording and generate a draft. Local drafting keeps the first observed order of changes, collapses repeats and appends untouched fields as inferred. Recorded submit clicks never authorize a submission.
3. Extract a development sample or upload a single-page WorkTwin synthetic text PDF up to 2 MiB. Check the preview, correct fields and validate changes. Preview values are temporary and are never stored in a workflow.
4. Review the mapping from each invoice variable to its matching ledger field. Rename the workflow or change field order, then save a revised draft. The approval and verification steps are fixed. Confirm review and approve the workflow when satisfied.
5. Select versions in the library to inspect saved plans. Each draft, edit or approval adds a snapshot in artifacts/workflows.sqlite. Editing the latest approved workflow creates a fresh draft. No workflow can run from this screen.

### Optional AI assistance

The default launch uses local rules. Workflow Studio offers a separate opt-in for ordering sanitized demonstration actions. The local model chooses whether first or last edits determine order. A hosted model can propose a permutation of the ten field identifiers. The server constructs all browser actions, preserves the approval gate and rejects unknown instructions.

Studio and Run offer a second opt-in for invoice preview. Only the validated synthetic description, subtotal, tax and total go to the selected provider. Leave this off for sensitive content. The model suggests an expense category and identifies the payable amount. An inconsistent amount or invalid response blocks that preview. Retry with AI off to inspect the deterministic extraction. Editing fields clears the suggestion. Categories never change the ledger or workflow. The dashboard shows a category only if the model and a single set of reviewed description terms agree. Missing or conflicting evidence prompts manual category review. This advisory message does not block a validated invoice from reaching the required human approval step.

Each request makes at most one model call, with no retry, a 15-second HTTP inactivity timeout and output caps of 64 tokens for preview, 32 for local ordering and 300 for hosted ordering. Execution makes zero calls. The model_events table in artifacts/workflows.sqlite records proposal outcomes, time, model, provider, latency and available token counts. It excludes prompts and responses. Set spending limits with the hosted provider before enabling it. Hosted quality and cost remain unmeasured.

**Native local model on Windows x64**

After the normal native setup, use PowerShell in the repository root. This optional launcher uses Qwen2.5-0.5B-Instruct (Q4_K_M) in an isolated headless Chromium worker via wllama 4.1.0. The worker loads local files and has no ledger session. Download the two artifacts once into the ignored .runtime folder. The launcher verifies the model, JavaScript and WebAssembly hashes before startup.

```powershell
New-Item -ItemType Directory -Force .runtime | Out-Null
curl.exe -fLS -o .runtime/wllama.tgz "https://registry.npmjs.org/@wllama/wllama/-/wllama-4.1.0.tgz"
tar.exe -xf .runtime/wllama.tgz -C .runtime package/esm/index.js package/esm/wasm/wllama.wasm
curl.exe -fLS -o .runtime/qwen.gguf "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"
```

Run the synthetic check independently of the dashboard. Finish any pending approval and close the previous dashboard and ledger before using the last command. The model runs on loopback port 8080 for the session.

```powershell
.\.venv\Scripts\python.exe -m scripts.local_ai --check
.\.venv\Scripts\python.exe -m scripts.local_ai
```

**Hosted configuration**

For the standard dashboard launcher, set WORKTWIN_MODEL_URL to a trusted full HTTPS chat completions endpoint, WORKTWIN_MODEL to its model ID and WORKTWIN_MODEL_KEY to a bearer key in the process environment. The endpoint must support JSON object output. No dotenv file is loaded. Keep secrets out of Git.

## Run a synthetic invoice

1. Approve the exact version you want in Workflow Studio. Open [Run invoice](http://127.0.0.1:8000/#runs), select that version and preview a sample or upload a WorkTwin PDF. Check the extracted fields. Validate any edits before starting.
2. Start the run. A fresh headless Chromium context opens the fixed local invoice form, enters the fields in workflow order and requests review. Follow progress in the execution log. Only one invoice runs at a time.
3. At review, open the original PDF and compare the extracted and ledger values. The dashboard highlights differences. Reloading the page reconnects to the current run. Leaving the dashboard open or closing it never grants approval.
4. Choose Edit to end the current attempt and prepare corrected input for a fresh run. Reject and Cancel stop before submission. Approve and submit authorizes one write for this review only. Once dispatch begins, cancellation cannot reverse it.
5. WorkTwin rechecks the review and reads the saved record through the ledger's read-only endpoint. Completion requires an exact match. Open Verification evidence to compare expected and saved fields. The portal enforces uniqueness on normalized vendor and invoice number.

### Verification and recovery

WorkTwin recognizes a fixed list of alternative field labels, reordered review rows and the alternative review button Check invoice. A field must match a single known label, field name and control type. The final submit button still requires its original accessible name and action.

Review exceptions appears on Run invoice when a run pauses. Inspect the reason and ledger before choosing a recovery action.

- **Resume with fresh review** is available for recoverable pre-dispatch failures. WorkTwin revalidates the original PDF, fields and approved workflow, opens a new browser and refills the form. Earlier approvals are invalidated. The same run retains its action and automated time budgets. At most two operator resumes are allowed.
- **Recheck saved record** performs a read-only lookup using the record ID stored before dispatch. This is the only recovery action after a possible write. An unavailable or mismatched record remains paused. A new attempt for that vendor and invoice number is blocked while the result is unresolved.
- **Inspect ledger** is the manual path for duplicates, blocked actions and exhausted budgets. Never assume a timeout means a write failed. Old interrupted runs without an identifier may require manual investigation.

The report includes recovery events and verification attempts with timestamps, HTTP status when available, expected and saved values, and field differences. A dashboard restart never automatically repeats a submission. Finish pending approvals before restarting when possible. Run only one dashboard process against a given checkpoint database.

The executor allows up to 40 browser steps, two retries on safe field timeouts, ten seconds per element and 120 seconds of automated work excluding the human decision. Submission is never retried. The executor uses no model calls. The local artifacts/runs.sqlite database retains synthetic PDFs, validated and extracted fields, decision evidence and timestamped checkpoints. Download the latest JSON report from the execution log or access a specific run at /api/runs/{run_id}. The servers do not implement multi-user access control or automatic data expiry.

## Measure operator time savings

Use the native installation after building the dashboard. Finish any existing review, save unsaved demonstrations and stop the current dashboard and ledger before launching the study. The command reserves ports 8000 and 8001 and uses a second temporary loopback port for manual entry.

```powershell
uv run --locked python -m scripts.study
```

1. Follow the terminal prompts. Review and approve a workflow from the scripted sample in the new study workspace. This setup time is excluded.
2. For each task, press Enter to start. Use the tabs opened by the study. In the manual task, enter the PDF into the manual ledger and check the saved details. In the assisted task, select the specified PDF, preview it and review the proposed submission. Approve only correct entries. Wait for saved-record verification.
3. Return to the terminal and press Enter when the task ends, including if it failed. Close the task tabs before the next attempt. Each pair uses the same invoice on separate ledgers. Order alternates between pairs to reduce practice effects.
4. Inspect `results.json` inside the printed `artifacts/studies/<id>` directory. Six pairs run by default. Use `--pairs 1` for rehearsal or choose up to 16. Keep rehearsal results separate. The study retains the generated test data, local ledgers and run log in its own directory.

Elapsed time includes opening tabs, entry, review, verification and returning to the terminal. Each pair contributes `100 ? (manual seconds ? assisted seconds) / manual seconds`. The report shows the median of verified pairs. The 50% target stays unresolved if any planned attempt is missing or incorrect. This is a local operator measurement with possible practice effects. It does not establish savings for other users.

Run history also shows automated execution time and time between each review request and operator decision. These intervals omit setup and preview, so use the paired study for end-to-end comparisons.

## Evaluate the local executor

Open [Evaluation](http://127.0.0.1:8000/#benchmark) for the published synthetic benchmark. Filter the trial table by executor, scenario, safety cases or failed checks. The snapshot is separate from live dashboard statistics. Read the [evaluation notes](docs/evaluation.md) before interpreting the comparison.

Run the following from the repository root after setup. The benchmark uses fresh local ledgers on temporary loopback ports. Keep the computer available for several minutes while the browser trials run sequentially.

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark
```

The first line prints the unique output directory under artifacts/benchmarks. Pass that directory to the scorer, replacing RUN_ID below.

```powershell
.\.venv\Scripts\python.exe -m scripts.score artifacts/benchmarks/RUN_ID
```

The scorer writes benchmark.json inside that run directory. A rerun does not replace the published snapshot. To publish a reviewed result locally, copy that JSON to apps/web/public/benchmark.json, update the evaluation notes and rebuild the frontend. Keep generated PDFs, traces and SQLite files outside Git.

## Verify

CI checks out the source with read-only permissions, installs locked dependencies, builds the frontend and runs lint and the full regression suite on Linux. A separate job builds and boots Compose and checks the sample trace, HTTP endpoints and empty test ledger. Neither job deploys a public service. Run these native checks from PowerShell after setup.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp=artifacts/test-$([guid]::NewGuid())
.\.venv\Scripts\ruff.exe check apps scripts tests worktwin
```

Build the frontend before running tests. The baseline uses a temporary ledger and known synthetic input. It simulates the operator decision for testing and compares the read-only saved record with the fixture. Recorder tests cover consent, scope, masking, lifecycle and playback. See the [requirements](docs/mvp-requirements.md) and [technical plan](docs/technical-plan.md) for the full evaluation scope.
