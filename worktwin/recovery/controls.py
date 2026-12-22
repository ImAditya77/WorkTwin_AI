"""The only accepted alternatives are reviewed names on known ledger controls."""

from worktwin.schemas.invoice import LABELS

ALIASES = {
    "vendor": ("Supplier name", "Vendor"),
    "invoice_number": ("Invoice ID", "Invoice no."),
    "invoice_date": ("Issue date",),
    "due_date": ("Payment due",),
    "currency": ("Invoice currency",),
    "subtotal": ("Net amount",),
    "tax": ("Tax",),
    "total": ("Grand total",),
    "purchase_order": ("PO number",),
    "description": ("Memo",),
}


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
    for label in (LABELS[key], *ALIASES[key]):
        candidate = (
            form.get_by_role("combobox", name=label, exact=True)
            if key == "currency"
            else form.get_by_label(label, exact=True)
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
    lookup = {label: k for k in LABELS for label in (LABELS[k], *ALIASES[k])}
    if any(label not in lookup for label in labels) or len(
        {lookup[label] for label in labels}
    ) != len(LABELS):
        raise Pause("Unknown or repeated review labels.", "review_changed")
    return {
        lookup[label]: "" if v == "—" and not expected[lookup[label]] else v
        for label, v in zip(labels, values, strict=True)
    }
