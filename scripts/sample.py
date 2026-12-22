"""Create a scripted trace using a separate test ledger. No decisions are submitted."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from apps.mock_portal.main import create_app
from scripts.launch import listen, service
from worktwin.capture.recorder import Recorder, now
from worktwin.extraction.invoice import extract
from worktwin.planner.invoice import interpret
from worktwin.schemas.invoice import LABELS

SAMPLE_ID = "00000000000000000000000000000001"


def seed():
    directory = Path("artifacts/demonstrations")
    saved = directory / f"{SAMPLE_ID}.json"
    if saved.exists():
        return saved
    pdf = Path("data/synthetic_invoices/development/WT-1002.pdf")
    fields = extract(pdf.read_bytes())["fields"]
    with (
        TemporaryDirectory() as tmp,
        listen() as sock,
        service(create_app(Path(tmp) / "sample.sqlite"), sock) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch()
        rec = Recorder(url)
        rec.id = SAMPLE_ID
        rec.started = now()
        page = rec.attach(browser.new_context())
        page.set_default_timeout(10000)
        rec.capture(page)
        page.get_by_role("link", name="New invoice").click()
        page.get_by_role("heading", name="New invoice").wait_for()
        rec.capture(page)
        for key, label in LABELS.items():
            if key == "currency":
                page.get_by_role("combobox", name=label).select_option(fields[key])
            elif fields[key]:
                page.get_by_label(label, exact=True).fill(fields[key])
        page.get_by_role("button", name="Review invoice").click()
        page.get_by_role("heading", name="Review invoice").wait_for()
        rec.capture(page)
        rec.stop.set()
        browser.close()
        rec.state = "review"
        trace = rec.snapshot()
        interpret(SAMPLE_ID, trace["events"])
    directory.mkdir(parents=True, exist_ok=True)
    tmpfile = saved.with_suffix(".tmp")
    tmpfile.write_text(json.dumps(trace), encoding="utf-8")
    tmpfile.replace(saved)
    return saved


if __name__ == "__main__":
    print(seed())
