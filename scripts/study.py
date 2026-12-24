"""Time matched synthetic tasks with a real operator in an isolated workspace."""

import argparse
import json
import os
import sqlite3
import sys
import time
import webbrowser
from contextlib import ExitStack, chdir, closing
from pathlib import Path
from shutil import copytree
from statistics import median
from uuid import uuid4

from apps.mock_portal.main import create_app
from scripts.generate import generate
from scripts.launch import listen, service
from scripts.sample import seed


def report(rows, planned):
    pairs = {}
    for row in rows:
        modes = pairs.setdefault(row["invoice"], {})
        if row["mode"] in modes or row["mode"] not in ("manual", "assisted"):
            raise ValueError("Duplicate or unknown study arm.")
        modes[row["mode"]] = row
    savings = []
    for pair in pairs.values():
        if len(pair) == 2 and all(row["verified"] for row in pair.values()):
            manual = pair["manual"]["seconds"]
            assisted = pair["assisted"]["seconds"]
            savings.append(100 * (manual - assisted) / manual)
    complete = len(savings) == planned and len(rows) == 2 * planned
    return {
        "planned_pairs": planned,
        "verified_pairs": len(savings),
        "failed_attempts": sum(not r["verified"] for r in rows),
        "median_percent_saved": round(median(savings), 2) if savings else None,
        "target_met": median(savings) >= 50 if complete else None,
        "attempts": rows,
    }


def records(path):
    with closing(sqlite3.connect(path)) as db:
        return {
            key: json.loads(payload)
            for key, payload in db.execute("SELECT id,payload FROM invoices")
        }


def verified(before, after, fields, run=None):
    added = set(after) - set(before)
    if len(added) != 1 or any(after.get(k) != v for k, v in before.items()):
        return False
    key = next(iter(added))
    if after[key] != fields:
        return False
    return run is None or (
        run.get("state") == "completed"
        and run.get("record_id") == key
        and run.get("actual") == fields
        and run.get("decision") == "approve"
    )


def measure(mode, fields, urls, read_run):
    number = fields["invoice_number"]
    assisted = mode == "assisted"
    db = Path("artifacts") / f"{mode}.sqlite"
    input(f"\n{number} / {mode}. Press Enter to start the timer and open the task. ")
    before = records(db)
    start = time.monotonic()
    if assisted:
        webbrowser.open_new_tab(urls["dashboard"] + "/#runs")
        print(f"Choose {number}.pdf. Preview, run, review and wait for verification.")
    else:
        webbrowser.open_new_tab(urls["dashboard"] + f"/samples/{number}.pdf")
        webbrowser.open_new_tab(urls["manual"] + "/new")
        print(
            "Enter the PDF fields manually. Review the saved details against the PDF."
        )
    input("Press Enter when finished, including if the attempt failed. ")
    elapsed = max(0.001, round(time.monotonic() - start, 3))
    run = (read_run() or {}) if assisted else None
    return {
        "invoice": number,
        "mode": mode,
        "seconds": elapsed,
        "verified": verified(before, records(db), fields, run),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=6, choices=range(1, 17))
    args = parser.parse_args()

    if "apps.api.runs" in sys.modules or "apps.api.studio" in sys.modules:
        raise SystemExit("Start this study as a dedicated CLI process.")
    root = Path.cwd()
    output = root / "artifacts" / "studies" / uuid4().hex
    with ExitStack() as stack:
        try:
            dashboard = stack.enter_context(listen(8000))
            assisted = stack.enter_context(listen(8001))
            manual = stack.enter_context(listen())
        except OSError as exc:
            raise SystemExit(
                "Finish the existing session and close both servers first."
            ) from exc
        print("Isolated study workspace", output, flush=True)
        copytree(root / "apps/web/dist", output / "apps/web/dist")
        stack.enter_context(chdir(output))
        os.environ["WORKTWIN_RUN_DIR"] = "artifacts"
        os.environ["WORKTWIN_HEADLESS"] = "1"
        for key in ("WORKTWIN_MODEL", "WORKTWIN_MODEL_KEY", "WORKTWIN_MODEL_URL"):
            os.environ.pop(key, None)
        samples = generate()
        seed()
        from apps.api import runs, studio
        from apps.api.main import app

        stack.callback(studio.engine.dispose)
        runs.runs.origin = stack.enter_context(
            service(create_app("artifacts/assisted.sqlite"), assisted)
        )
        urls = {
            "manual": stack.enter_context(
                service(create_app("artifacts/manual.sqlite"), manual)
            ),
            "dashboard": stack.enter_context(service(app, dashboard)),
        }
        print(
            "Use only the study tabs. In Workflow Studio generate and review the sample draft."
        )
        webbrowser.open_new_tab(urls["dashboard"] + "/#studio")
        input("Approve the workflow yourself when ready, then press Enter. ")
        if not any(v["state"] == "approved" for v in studio.library()["versions"]):
            raise SystemExit("No approved workflow. No trials started.")
        rows = []
        for i, sample in enumerate(
            [r for r in samples if "development" in r["file"]][8 : 8 + args.pairs]
        ):
            for mode in (
                ("manual", "assisted") if i % 2 == 0 else ("assisted", "manual")
            ):
                row = measure(mode, sample["expected"], urls, runs.runs.read)
                rows.append(row)
                result = report(rows, args.pairs)
                Path("results.json").write_text(
                    json.dumps(result, indent=2), encoding="utf-8"
                )
                print(row)
                if runs.runs.active:
                    input(
                        "Finish or cancel the active attempt before continuing. Press Enter once idle. "
                    )
                    while runs.runs.active:
                        input(
                            "An attempt is still active. Resolve it before pressing Enter. "
                        )
        input("Close the study tabs, then press Enter to stop the study servers. ")
        print("Median percent saved on verified pairs", result["median_percent_saved"])
        print(
            "50% target met", result["target_met"], "(None means incomplete evidence)"
        )


if __name__ == "__main__":
    main()
