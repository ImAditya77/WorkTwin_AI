"""Exercise the local LLM on synthetic inputs without starting the ledger."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from scripts.generate import generate
from worktwin.extraction.invoice import extract
from worktwin.models.chat import provider
from worktwin.models.review import review
from worktwin.planner.invoice import interpret, steps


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


if __name__ == "__main__":
    main()
