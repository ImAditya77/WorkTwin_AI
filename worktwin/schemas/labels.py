"""Reviewed label vocabulary shared by synthetic forms and documents."""

import re

from worktwin.schemas.invoice import LABELS

ALIASES = {
    "vendor": ("Supplier name", "Vendor", "Supplier"),
    "invoice_number": ("Invoice ID", "Invoice no."),
    "invoice_date": ("Issue date", "Date issued"),
    "due_date": ("Payment due", "Due by"),
    "currency": ("Invoice currency",),
    "subtotal": ("Net amount",),
    "tax": ("Tax",),
    "total": ("Grand total",),
    "purchase_order": ("PO number", "PO no."),
    "description": ("Memo", "Item description"),
}


def label_pattern(label):
    words = r"\s+".join(re.escape(word) for word in label.split())
    return re.compile(r"^\s*" + words + r"\s*:?\s*$", re.IGNORECASE)


PATTERNS = {
    key: [(label, label_pattern(label)) for label in (canonical, *ALIASES[key])]
    for key, canonical in LABELS.items()
}


def label_key(text):
    normalized = " ".join(text.split())
    if not normalized.isascii():
        return None
    matches = [
        key
        for key, options in PATTERNS.items()
        if any(pattern.fullmatch(normalized) for _, pattern in options)
    ]
    return matches[0] if len(matches) == 1 else None
