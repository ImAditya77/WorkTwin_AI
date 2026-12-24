from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from worktwin.models.chat import propose, provider
from worktwin.schemas.invoice import LABELS


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order: list[str] = Field(min_length=len(LABELS), max_length=len(LABELS))

    @model_validator(mode="after")
    def check_targets(self):
        if set(self.order) != set(LABELS):
            raise ValueError("Include each invoice field exactly once.")
        return self


class Workflow(Order):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")
    demo: str = Field(pattern="^[a-f0-9]{32}$")
    observed: list[str]
    strategy: Literal["local", "hosted", "local_llm"]
    usage: dict[str, int | str]


def steps(plan: Workflow):
    return [
        {"action": "open", "target": "new"},
        *[
            {
                "action": "select" if k == "currency" else "fill",
                "target": k,
                "source": f"invoice.{k}",
                "optional": k in {"description", "purchase_order"},
                "observed": k in plan.observed,
            }
            for k in plan.order
        ],
        {"action": "review", "target": "review"},
        {"action": "require_approval", "target": "current_invoice"},
        {"action": "submit", "target": "approve"},
        {"action": "verify", "target": "unique_matching_record"},
    ]


class Sequence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: Literal["first_edit", "last_edit"]


def suggest(trace):
    if provider() == "local":
        choice, usage = propose(
            "Infer the intended order of invoice fields. Choose first_edit to preserve original entry order when later edits are corrections. Choose last_edit if the user restarted entry. Return JSON with key sequence.",
            {"actions": trace},
            Sequence,
            32,
        )
        edits = [k for k in trace if k in LABELS]
        if choice.sequence == "last_edit":
            edits = list(dict.fromkeys(reversed(edits)))[::-1]
        usage["sequence"] = choice.sequence
        return list(dict.fromkeys([*edits, *LABELS])), usage
    result, usage = propose(
        'Infer the intended invoice entry sequence. Resolve repeated edits and premature reviews. Return only JSON {"order":[...]} including every field once. Include untouched defaults in logical order.',
        {"fields": list(LABELS), "actions": trace},
        Order,
    )
    return result.order, usage


def interpret(key, events, hosted=False):
    trace = []
    seen = []
    opened = reviewed = False
    for event in events:
        action, target = event.get("action"), event.get("target")
        if action == "navigate" and target == "New invoice":
            if opened and not reviewed:
                raise ValueError(
                    "Multiple invoice forms. Record one invoice at a time."
                )
            opened = True
            reviewed = False
            trace.append("open")
        elif opened and action == "change" and target in LABELS:
            if target not in seen:
                seen.append(target)
            trace.append(target)
        elif opened and action == "click" and target == "review":
            trace.append("review")
        elif opened and action == "navigate" and target == "Review invoice":
            reviewed = True
        elif opened and action == "navigate" and target == "Invoices":
            raise ValueError(
                "Record a single invoice and stop at review or confirmation."
            )
    if not reviewed or not seen:
        raise ValueError(
            "Record field changes and reach the Review invoice page first."
        )
    order = seen + [k for k in LABELS if k not in seen]
    usage = {}
    if hosted:
        order, usage = suggest(trace)
    return Workflow(
        name="Invoice entry",
        demo=key,
        order=order,
        observed=seen,
        strategy=("local_llm" if usage.get("provider") == "local" else "hosted")
        if hosted
        else "local",
        usage=usage,
    )
