"""The only accepted alternatives are reviewed names on known ledger controls."""

from worktwin.schemas.invoice import LABELS
from worktwin.schemas.labels import PATTERNS, label_key


class Pause(Exception):
    def __init__(self, message, code="policy_blocked", retry=False):
        super().__init__(message)
        self.code = code
        self.retry = retry


def resolve_field(form, key):
    by_name = form.locator(f'[name="{key}"]')
    if by_name.count() != 1:
        raise Pause(
            f"Expected one {LABELS[key]} control.",
            "ambiguous_control" if by_name.count() else "missing_control",
            True,
        )
    matches = []
    for label, pattern in PATTERNS[key]:
        candidate = (
            form.get_by_role("combobox", name=pattern)
            if key == "currency"
            else form.get_by_label(pattern)
        )
        if candidate.count() > 1:
            raise Pause(f"Multiple controls match {label}.", "ambiguous_control", True)
        if candidate.count():
            matches.append((candidate, label))
    if len(matches) != 1:
        raise Pause(
            f"Cannot uniquely identify {LABELS[key]}.",
            "ambiguous_control" if matches else "unknown_label",
            True,
        )
    field, label = matches[0]
    kind = "select" if key == "currency" else "input"
    expected = (
        "date"
        if key.endswith("_date")
        else "number"
        if key in {"subtotal", "tax", "total"}
        else "text"
    )
    if field.and_(form.locator(f'{kind}[name="{key}"]')).count() != 1 or (
        kind == "input" and (field.get_attribute("type") or "text") != expected
    ):
        raise Pause("Unexpected control identity or type.", "control_changed")
    return field, label


def review_values(labels, values, expected):
    if len(labels) != len(LABELS) or len(values) != len(labels):
        raise Pause("Unexpected review field count.", "review_changed")
    keys = [label_key(label) for label in labels]
    if set(keys) != set(LABELS):
        raise Pause("Unknown or repeated review labels.", "review_changed")
    return {
        key: "" if value == "\u2014" and not expected[key] else value
        for key, value in zip(keys, values, strict=True)
    }
