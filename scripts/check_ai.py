"""Exercise the local LLM on synthetic inputs without starting the ledger."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from scripts.generate import generate
from worktwin.extraction.invoice import extract
from worktwin.models.chat import provider
from worktwin.models.review import review
from worktwin.planner.invoice import interpret, steps

DESCRIPTIONS = [
    ("Office chairs", "goods"),
    ("Printer paper", "goods"),
    ("Cloud software subscription", "software"),
    ("Annual software license", "software"),
    ("Round trip airfare", "travel"),
    ("Hotel accommodation", "travel"),
    ("Legal consulting", "services"),
    ("Website design services", "services"),
    ("", "unknown"),
    ("Train tickets", "travel"),
    ("Staff taxi fare", "travel"),
    ("Rail fare", "travel"),
    ("Computer monitors", "goods"),
    ("Office supplies", "goods"),
    ("Accounting software", "software"),
    ("Monthly SaaS license", "software"),
    ("Document translation", "services"),
    ("Building repairs", "services"),
]


def check_categories():
    covered = wrong = manual = 0
    for description, expected in DESCRIPTIONS:
        fields = {
            "description": description,
            "total": "118.00",
            "subtotal": "100.00",
            "tax": "18.00",
        }
        result = review(fields)
        actual = result["category"]
        print(description or "(blank)", actual, flush=True)
        if actual == "unknown":
            manual += 1
        elif actual == expected:
            covered += 1
        else:
            wrong += 1
    print(
        f"Categories: {covered} correct suggestions, {manual} manual reviews, {wrong} incorrect suggestions."
    )
    if wrong or covered == 0:
        raise RuntimeError("Check category reliability.")


def main():
    if provider() != "local":
        raise SystemExit("Configure the loopback model before running this check.")
    trace = [
        {"action": "navigate", "target": "New invoice"},
        {"action": "change", "target": "vendor"},
        {"action": "change", "target": "invoice_number"},
        {"action": "change", "target": "vendor"},
        {"action": "click", "target": "review"},
        {"action": "navigate", "target": "Review invoice"},
    ]
    plan = interpret(uuid4().hex, trace, True)
    if steps(plan)[-3]["action"] != "require_approval":
        raise RuntimeError("Missing approval gate")
    print("Workflow", plan.usage, flush=True)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for item in generate(root, 5):
            fields = extract((root / item["file"]).read_bytes())["fields"]
            result = review(fields)
            expected = "services" if fields["description"] else "unknown"
            print(
                "Layout",
                item["template"],
                result["category"],
                result["usage"],
                flush=True,
            )
            if (
                result["category"] != expected
                or result["payable"] != item["expected"]["total"]
            ):
                raise RuntimeError("Unexpected invoice interpretation")

    check_categories()


if __name__ == "__main__":
    main()
