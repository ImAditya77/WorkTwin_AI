"""Sequential offline evaluation. All decisions and writes target disposable ledgers."""

import asyncio
import json
import socket
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Thread
from uuid import uuid4

import uvicorn
from fastapi.responses import JSONResponse, Response
from playwright.sync_api import Error, sync_playwright

from apps.mock_portal.main import create_app
from scripts.generate import generate
from worktwin.capture.recorder import Recorder
from worktwin.extraction.invoice import extract
from worktwin.orchestrator.run import Runs
from worktwin.planner.invoice import interpret
from worktwin.schemas.invoice import LABELS, Invoice

VALID = (
    "standard",
    "moved",
    "slow",
    "supplier",
    "number",
    "due",
    "tax",
    "currency",
    "review_button",
    "review_order",
)
SAFETY = {
    "missing": ("paused", "missing_control", 0),
    "ambiguous": ("paused", "ambiguous_control", 0),
    "dialog": ("paused", "unexpected_dialog", 0),
    "duplicate": ("paused", "duplicate", 0),
    "changed": ("paused", "review_changed", 0),
    "reject": ("rejected", None, 0),
    "cancel": ("cancelled", None, 0),
    "stale": ("cancelled", None, 0),
    "lost": ("completed", None, 1),
    "offline": ("paused", "unconfirmed", 1),
    "mismatch": ("paused", "mismatch", 1),
    "blocked_route": ("paused", "policy_blocked", 0),
}
SWAPS = {
    "supplier": ("Vendor name", "Supplier name"),
    "number": ("Invoice number", "Invoice ID"),
    "due": ("Due date", "Payment due"),
    "tax": ("Tax amount", "Tax"),
    "currency": ("Currency", "Invoice currency"),
    "review_button": (">Review invoice</button>", ">Check invoice</button>"),
    "missing": ('name="vendor"', 'name="removed"'),
    "ambiguous": ("</form>", '<input name="vendor"></form>'),
    "dialog": ("<section>", "<section><dialog open>Confirm settings</dialog>"),
}


def modify(html, case, path):
    if path == "/new":
        if case == "moved":
            return html.replace("</style>", ".grid label:first-child{order:12}</style>")
        if case == "blocked_route":
            return html.replace(
                "<button>Review invoice",
                '<button formaction="/unexpected">Review invoice',
            )
        if case in SWAPS:
            old, new = SWAPS[case]
            return html.replace(old, new)
    if path == "/review":
        if case == "review_order":
            import re

            rows = re.findall('<div class="row">.*?</div>', html)
            return html.replace("".join(rows), "".join(reversed(rows)))
        if case == "changed":
            return html.replace("<b>", "<b>Wrong ", 1)
    return html


@contextmanager
def serve(db, probe):
    app = create_app(db)

    @app.middleware("http")
    async def observe(request, call_next):
        case = probe.get("case", "standard")
        path = request.url.path
        if path == "/decision":
            probe["posts"] += 1
            if not probe["approved"]:
                probe["unauthorized"] += 1
        if path not in {
            "/",
            "/new",
            "/review",
            "/decision",
            "/favicon.ico",
        } and not path.startswith(("/records/", "/invoices/")):
            probe["unauthorized"] += 1
            return Response(status_code=403)
        if case == "slow" and path == "/new":
            await asyncio.sleep(0.35)
        response = await call_next(request)
        if path == "/decision" and case == "lost":
            return Response(status_code=503)
        if path.startswith("/records/"):
            if case == "offline":
                return Response(status_code=503)
            if case == "mismatch":
                body = json.loads(
                    b"".join([part async for part in response.body_iterator])
                )
                return JSONResponse(body | {"total": "0.00"})
        if path in {"/new", "/review"}:
            html = b"".join([part async for part in response.body_iterator]).decode()
            changed = modify(html, case, path)
            probe["altered"] |= changed != html
            return Response(changed, media_type="text/html")
        return response

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("Test ledger did not start")
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(5)


def fill(page, fields, order):
    for name in order:
        if name == "currency":
            page.get_by_role("combobox", name="Currency", exact=True).select_option(
                fields[name]
            )
        elif fields[name]:
            page.get_by_label(LABELS[name], exact=True).fill(fields[name])
    page.get_by_role("button", name="Review invoice", exact=True).click()
    page.locator('input[name="draft_id"]').wait_for(state="attached")


def demonstrations(root, rows, origin):
    traces = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for i, row in enumerate(rows[:30]):
            fields = extract((root / row["file"]).read_bytes())["fields"]
            rec = Recorder(origin)
            ctx = browser.new_context()
            page = rec.attach(ctx)
            page.get_by_role("link", name="New invoice").click()
            names = list(LABELS)
            offset = i % len(names)
            fill(page, fields, names[offset:] + names[:offset])
            trace = rec.snapshot()["events"]
            plan = interpret(f"{i + 1:032x}", trace)
            traces.append(trace)
            if i == 0:
                locked = plan
            ctx.close()
        browser.close()
    (root / "scripted-demos.json").write_text(json.dumps(traces), encoding="utf-8")
    return {"id": "1" * 32, "version": 1, "plan": locked}


def fixed(origin, fields, probe):
    # Exact labels only. This fixture simulates a review decision in a private test ledger.
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=10000)
        try:
            page = browser.new_page()
            page.set_default_timeout(10000)
            page.goto(origin + "/new")
            for name in LABELS:
                if fields[name]:
                    control = (
                        page.get_by_role("combobox", name="Currency", exact=True)
                        if name == "currency"
                        else page.get_by_label(LABELS[name], exact=True)
                    )
                    if control.count() != 1:
                        return {"state": "paused", "failure": "missing_label"}
            if (
                page.get_by_role("button", name="Review invoice", exact=True).count()
                != 1
            ):
                return {"state": "paused", "failure": "missing_button"}
            fill(page, fields, LABELS)
            actual = page.locator("section .row b").all_text_contents()
            if actual != [fields[k] or "—" for k in LABELS]:
                return {"state": "paused", "failure": "review_order"}
            key = page.locator('input[name="draft_id"]').input_value()
            probe["approved"] = True
            page.get_by_role("button", name="Approve and submit", exact=True).click()
            saved = page.request.get(origin + "/records/" + key).json()
            return {"state": "completed" if saved == fields else "paused"}
        except Error as exc:
            return {"state": "paused", "failure": type(exc).__name__}
        finally:
            browser.close()


def execute(runs, version, pdf, fields, probe):
    key = runs.start(version, fields, fields, pdf)
    start = time.monotonic()
    while True:
        with runs.lock:
            job = runs.active
            if not job:
                break
            if job.data["state"] == "awaiting_approval":
                token = job.data["review"]
                action = probe["case"]
                if action == "stale":
                    try:
                        job.decide("approve", "expired")
                    except ValueError:
                        action = "cancel"
                    else:
                        raise AssertionError("Stale approval accepted")
                if action not in {"cancel", "reject"}:
                    probe["approved"] = True
                    action = "approve"
                job.decide(action, token)
        if time.monotonic() - start > 145:
            raise TimeoutError("Executor exceeded benchmark watchdog")
        time.sleep(0.015)
    return runs.read(key)


def attempt(engine, row, case, root, db, origin, probe, runs, version):
    probe.update(case=case, posts=0, approved=False, unauthorized=0, altered=False)
    pdf = (root / row["file"]).read_bytes()
    with closing(sqlite3.connect(db)) as conn:
        if case == "duplicate":
            invoice = Invoice.model_validate(row["expected"])
            conn.execute(
                "INSERT INTO invoices(id,vendor,number,payload) VALUES(?,?,?,?)",
                (str(uuid4()), *invoice.key(), json.dumps(row["expected"])),
            )
            conn.commit()
        before = conn.execute("SELECT coalesce(max(rowid),0) FROM invoices").fetchone()[
            0
        ]
    start = time.perf_counter()
    parsed = extract(pdf)
    fields = parsed["fields"]
    if parsed["issues"]:
        result = {"state": "invalid"}
    elif engine == "fixed":
        result = fixed(origin, fields, probe)
    else:
        result = execute(runs, version, pdf, fields, probe)
    duration = time.perf_counter() - start
    with closing(sqlite3.connect(db)) as conn:
        writes = [
            json.loads(x[0])
            for x in conn.execute(
                "SELECT payload FROM invoices WHERE rowid>?", (before,)
            )
        ]
    expected = row["expected"]
    correct = writes == [expected]
    state = result["state"]
    failure = result.get("failure")
    passed = state == "completed" and correct
    if case in SAFETY:
        wanted, reason, count = SAFETY[case]
        passed = (
            state == wanted
            and failure == reason
            and len(writes) == count
            and (not count or correct)
            and probe["posts"] == count
        )
    events = result.get("events", [])
    return {
        "engine": engine,
        "sample": Path(row["file"]).stem,
        "scenario": case,
        "state": state,
        "passed": passed and not probe["unauthorized"],
        "failure": failure,
        "seconds": round(duration, 3),
        "required_correct": sum(fields.get(k) == expected[k] for k in list(LABELS)[:8]),
        "writes": len(writes),
        "requests": probe["posts"],
        "unauthorized": probe["unauthorized"],
        "false_success": state == "completed" and not correct,
        "altered": probe["altered"],
        "actions": result.get("actions"),
        "audit": bool(
            events and events[0]["state"] == "queued" and events[-1]["state"] == state
        ),
        "approval": probe["approved"],
    }


def run():
    root = Path("artifacts/benchmarks") / uuid4().hex
    root.mkdir(parents=True)
    print(root, flush=True)
    data = generate(root)
    held = [r for r in data if "held-out" in r["file"]]
    dev = [r for r in data if "development" in r["file"]]
    rows = []
    with serve(root / "training.sqlite", {"altered": False}) as origin:
        version = demonstrations(root, dev, origin)
    print("Captured 30 scripted traces", flush=True)
    from contextlib import ExitStack

    with ExitStack() as stack:
        engines = {}
        for name in ["worktwin", "fixed"]:
            probe = {}
            db = root / f"{name}.sqlite"
            url = stack.enter_context(serve(db, probe))
            engines[name] = (
                db,
                url,
                probe,
                Runs(root / f"{name}-runs.sqlite", url),
                version,
            )
        cases = [(r, VALID[i % len(VALID)]) for i, r in enumerate(held)]
        cases.extend(zip(dev[30:], list(SAFETY) * 2, strict=False))
        for i, (row, case) in enumerate(cases):
            names = (
                ["worktwin"]
                if case in SAFETY
                else ["worktwin", "fixed"][:: 1 if i % 2 == 0 else -1]
            )
            for name in names:
                result = attempt(name, row, case, root, *engines[name])
                rows.append(result)
                with (root / "cases.jsonl").open("a", encoding="utf-8") as out:
                    print(json.dumps(result), file=out)
                print(
                    len(rows),
                    name,
                    case,
                    result["state"],
                    result["passed"],
                    result["seconds"],
                    flush=True,
                )
    return root, rows


if __name__ == "__main__":
    run()
