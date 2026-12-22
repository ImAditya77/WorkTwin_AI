"""Read the synthetic generator's inline and stacked label/value layouts."""

from collections import defaultdict
from io import BytesIO

import pdfplumber
from pydantic import ValidationError

from worktwin.schemas.invoice import LABELS, Invoice

LIMIT = 2 * 1024 * 1024


def extract(content: bytes):
    if len(content) > LIMIT or not content.startswith(b"%PDF-"):
        raise ValueError("Choose a synthetic PDF up to 2 MiB.")
    with pdfplumber.open(BytesIO(content), pages=[1, 2]) as doc:
        if len(doc.pages) != 1:
            raise ValueError("One invoice page required.")
        words = doc.pages[0].extract_words(extra_attrs=["fontname"])
    if "SYNTHETIC / TEST ONLY" not in " ".join(w["text"] for w in words):
        raise ValueError("Use a WorkTwin synthetic text PDF.")
    # Match by geometry rather than filename, field order or evaluation labels.
    rows = defaultdict(list)
    for w in words:
        if w["top"] > 100:
            rows[(round(w["top"]), w["fontname"])].append(w)
    labels = {label: key for key, label in LABELS.items()}
    anchors = {}
    values = []
    for (y, font), line in rows.items():
        groups = []
        for w in sorted(line, key=lambda word: word["x0"]):
            if not groups or w["x0"] - groups[-1][-1]["x1"] > 35:
                groups.append([])
            groups[-1].append(w)
        for group in groups:
            text = " ".join(w["text"] for w in group)
            x = group[0]["x0"]
            if "Bold" in font:
                values.append((x, y, text))
            elif text in labels:
                key = labels[text]
                if key in anchors:
                    raise ValueError(f"Ambiguous label for {text}.")
                anchors[key] = (x, y)
    fields = {}
    for x, y, text in values:
        matches = [
            key
            for key, (left, top) in anchors.items()
            if (abs(top - y) <= 3 and x > left + 80)
            or (8 <= y - top <= 26 and abs(left - x) < 4)
        ]
        if len(matches) != 1 or matches[0] in fields:
            raise ValueError("Ambiguous invoice layout. Review the PDF.")
        fields[matches[0]] = "" if text == "-" else text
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
