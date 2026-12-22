import json
import os
import time
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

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
    strategy: Literal["local", "hosted"]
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


def configured():
    return all(
        os.getenv(key)
        for key in ("WORKTWIN_MODEL", "WORKTWIN_MODEL_URL", "WORKTWIN_MODEL_KEY")
    )


def suggest(trace):
    # A single operator-requested call. No PDF, screenshot, free text or field value.
    url = os.environ["WORKTWIN_MODEL_URL"]
    if urlsplit(url).scheme != "https":
        raise ValueError("Use an HTTPS model endpoint.")
    model = os.environ["WORKTWIN_MODEL"]
    started = time.monotonic()
    response = httpx.post(
        url,
        headers={"Authorization": "Bearer " + os.environ["WORKTWIN_MODEL_KEY"]},
        timeout=15,
        json={
            "model": model,
            "max_tokens": 300,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": 'Infer the intended invoice entry sequence. Resolve repeated edits and premature reviews. Return only JSON {"order":[...]} including every field once. Include untouched defaults in logical order.',
                },
                {
                    "role": "user",
                    "content": json.dumps({"fields": list(LABELS), "actions": trace}),
                },
            ],
        },
    )
    response.raise_for_status()
    result = response.json()
    order = Order.model_validate_json(result["choices"][0]["message"]["content"])
    usage = result.get("usage") or {}
    return order.order, {
        "model": model,
        "latency_ms": int((time.monotonic() - started) * 1000),
        "tokens": int(usage.get("total_tokens", 0)),
    }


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
        strategy="hosted" if hosted else "local",
        usage=usage,
    )
