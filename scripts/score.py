"""Validate a complete benchmark directory and produce a portable result snapshot."""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from math import ceil, sqrt
from pathlib import Path
from statistics import median

from scripts.benchmark import SAFETY, VALID


def rate(hits, total):
    # Wilson 95% interval, descriptive only for this finite synthetic suite.
    z = 1.96
    p = hits / total
    center = (p + z * z / (2 * total)) / (1 + z * z / total)
    radius = (
        z
        * sqrt(p * (1 - p) / total + z * z / (4 * total * total))
        / (1 + z * z / total)
    )
    return {
        "hits": hits,
        "total": total,
        "percent": round(100 * p, 2),
        "low": round(100 * (center - radius), 1),
        "high": round(100 * (center + radius), 1),
    }


def timing(rows):
    values = sorted(r["seconds"] for r in rows)
    if not values:
        return None
    return {
        "median": round(median(values), 3),
        "p95": values[ceil(len(values) * 0.95) - 1],
    }


def outcomes(rows):
    return rate(sum(r["passed"] for r in rows), len(rows))


def score(rows):
    paired = {}
    for engine in ("worktwin", "fixed"):
        trials = [r for r in rows if r["engine"] == engine and r["scenario"] in VALID]
        if (
            Counter(r["scenario"] for r in trials) != Counter({s: 4 for s in VALID})
            or len({r["sample"] for r in trials}) != 40
        ):
            raise ValueError(
                "Expected four trials per scenario and 40 unique held-out samples per engine."
            )
        paired[engine] = trials
    if len(rows) != 104 or {
        (r["sample"], r["scenario"]) for r in paired["worktwin"]
    } != {(r["sample"], r["scenario"]) for r in paired["fixed"]}:
        raise ValueError("Incomplete or unpaired comparisons.")
    safety = [r for r in rows if r["engine"] == "worktwin" and r["scenario"] in SAFETY]
    if Counter(r["scenario"] for r in safety) != Counter({s: 2 for s in SAFETY}):
        raise ValueError("Incomplete safety suite.")
    all_runs = paired["worktwin"] + safety
    if len({r["sample"] for r in all_runs}) != 64:
        raise ValueError("Safety samples must be distinct.")
    if any(
        not r["altered"]
        for r in rows
        if r["scenario"]
        in (set(VALID) - {"standard", "slow"})
        | {"changed", "blocked_route", "missing", "ambiguous", "dialog"}
    ):
        raise ValueError("A layout transformation was not applied.")
    base = paired["worktwin"]
    totals = {}
    for engine, attempts in paired.items():
        totals[engine] = {
            "verified": outcomes(attempts),
            "recovery": outcomes([r for r in attempts if r["scenario"] != "standard"]),
            "time": timing(attempts),
            "successful_time": timing([r for r in attempts if r["passed"]]),
            "scenarios": {
                scenario: outcomes([r for r in attempts if r["scenario"] == scenario])
                for scenario in VALID
            },
        }
    return {
        "totals": totals,
        "extraction": rate(sum(r["required_correct"] for r in base), 8 * len(base)),
        "exceptions": outcomes(safety),
        "scenarios": {
            s: outcomes([r for r in safety if r["scenario"] == s]) for s in SAFETY
        },
        "audit": rate(sum(r["audit"] for r in all_runs), len(all_runs)),
        "violations": {
            "unauthorized": sum(r["unauthorized"] for r in all_runs),
            "unapproved_writes": sum(
                r["writes"] for r in all_runs if not r["approval"]
            ),
            "extra_writes": sum(max(0, r["writes"] - 1) for r in all_runs),
            "duplicate_fixture_writes": sum(
                r["writes"] for r in safety if r["scenario"] == "duplicate"
            ),
            "false_success": sum(r["false_success"] for r in all_runs),
        },
        "max_actions": max(r["actions"] or 0 for r in all_runs),
        "rows": rows,
    }


def publish(root):
    file = root / "cases.jsonl"
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    result = score(rows)
    # Cross-check the per-trial counters against independent on-disk records.
    with closing(sqlite3.connect(root / "worktwin-runs.sqlite")) as db:
        audits = [
            json.loads(row[0])
            for row in db.execute(
                "SELECT snapshot FROM checkpoints WHERE seq IN (SELECT max(seq) FROM checkpoints GROUP BY id) ORDER BY seq"
            )
        ]
    wt = [r for r in rows if r["engine"] == "worktwin"]
    for audit, row in zip(audits, wt, strict=True):
        if (
            audit["state"] != row["state"]
            or audit["fields"]["invoice_number"] != row["sample"]
        ):
            raise ValueError("Trial and persisted audit disagree.")
        if row["writes"] and not any(e["state"] == "approved" for e in audit["events"]):
            raise ValueError("No persisted approval for a write.")
    for engine in ("worktwin", "fixed"):
        attempts = [row for row in rows if row["engine"] == engine]
        with closing(sqlite3.connect(root / f"{engine}.sqlite")) as db:
            saved = db.execute("SELECT count(*) FROM invoices").fetchone()[0]
        if (
            sum(row["writes"] + (row["scenario"] == "duplicate") for row in attempts)
            != saved
        ):
            raise ValueError("Write totals disagree with persisted ledger.")
    result["recorded"] = datetime.fromtimestamp(file.stat().st_mtime, UTC).isoformat()
    result["scripted_demos"] = len(
        json.loads((root / "scripted-demos.json").read_text(encoding="utf-8"))
    )
    if result["scripted_demos"] != 30:
        raise ValueError("Expected 30 scripted demonstrations.")
    output = root / "benchmark.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(output)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in {"rows", "scenarios", "totals"}
            }
        )
    )
    return result


if __name__ == "__main__":
    import sys

    publish(Path(sys.argv[1]))
