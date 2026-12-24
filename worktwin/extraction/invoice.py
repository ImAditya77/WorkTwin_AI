"""Read the synthetic generator's inline and stacked label/value layouts."""

from collections import defaultdict
from io import BytesIO

import pdfplumber
from pydantic import ValidationError

from worktwin.schemas.invoice import LABELS, Invoice
from worktwin.schemas.labels import label_key

LIMIT = 2 * 1024 * 1024


def extract(content: bytes):
    if len(content) > LIMIT or not content.startswith(b"%PDF-"):
        raise ValueError("Choose a synthetic PDF up to 2 MiB.")
    with pdfplumber.open(BytesIO(content), pages=[1, 2]) as doc:
        if len(doc.pages) != 1:
            raise ValueError("One invoice page required.")
        words = doc.pages[0].extract_words(extra_attrs=["fontname"])
    header = " ".join(w["text"] for w in words if w["top"] <= 100)
    if header not in {"SYNTHETIC / TEST ONLY", "INVOICE SYNTHETIC / TEST ONLY"}:
        raise ValueError("Use a WorkTwin synthetic text PDF.")
    # Match by geometry rather than filename, field order or evaluation labels.
    rows = defaultdict(list)
    for w in words:
        if w["top"] > 100:
            rows[(round(w["top"]), w["fontname"])].append(w)
    anchors = {}
    fields = {}
    values = []
    for (y, _font), line in rows.items():
        groups = []
        for w in sorted(line, key=lambda word: word["x0"]):
            if not groups or w["x0"] - groups[-1][-1]["x1"] > 35:
                groups.append([])
            groups[-1].append(w)
        for group in groups:
            text = " ".join(w["text"] for w in group)
            x = group[0]["x0"]
            prefix, colon, inline = text.partition(":")
            key = label_key(prefix)
            if key is None:
                values.append((x, y, text))
                continue
            if key in anchors:
                raise ValueError("Repeated invoice label.")
            anchors[key] = (x, y)
            if colon and inline.strip():
                fields[key] = inline.strip()
    for x, y, text in values:
        # For side-by-side columns, never reach past an intervening label.
        matches = []
        for key, (left, top) in anchors.items():
            stacked = 8 <= y - top <= 26 and abs(left - x) < 4
            same_line = abs(top - y) <= 3 and x > left + 80
            if same_line and any(
                left < other_x < x and abs(other_y - y) <= 3
                for other_x, other_y in anchors.values()
            ):
                continue
            if stacked or same_line:
                matches.append(key)
        if len(matches) != 1 or matches[0] in fields:
            raise ValueError("Ambiguous invoice layout. Review the PDF.")
        fields[matches[0]] = text
    if anchors.keys() - fields.keys():
        raise ValueError("Invoice label without a unique value.")
    for key, value in fields.items():
        if value == "-":
            fields[key] = ""
    return validate(fields)


def validate(fields):
    try:
        return {
            "fields": Invoice.model_validate(fields).values_for_form(),
            "issues": [],
        }
    except ValidationError as exc:
        return {
            "fields": fields,
            "issues": [
                f"{LABELS.get(e['loc'][0], 'Invoice') if e['loc'] else 'Invoice'} — {e['msg']}"
                for e in exc.errors()
            ],
        }
