import pytest

from scripts.generate import generate
from scripts.variations import document
from worktwin.extraction.invoice import extract
from worktwin.recovery.controls import Pause, review_values
from worktwin.schemas.invoice import LABELS


def test_mixed_layouts(tmp_path):
    for i, row in enumerate(generate(tmp_path, 30)):
        fields = row["expected"]
        for layout in ("compact", "stacked", "columns"):
            parsed = extract(document(fields, layout, i))
            assert parsed == {"fields": fields, "issues": []}, (layout, i, parsed)


def test_ambiguous_documents(tmp_path):
    fields = generate(tmp_path, 1)[0]["expected"]
    for extra in [
        "Vendor name: Second supplier",
        "Grand total: 999.00",
        "Unrecognized amount: 12",
    ]:
        with pytest.raises(ValueError):
            extract(document(fields, "compact", extra=extra))
    assert extract(document(fields | {"total": "1.00"}, "compact"))["issues"]
    missing = fields.copy()
    del missing["invoice_number"]
    assert extract(document(missing, "columns"))["issues"]


def test_review_identity():
    values = dict.fromkeys(LABELS, "value")
    labels = list(LABELS.values())
    for replacement in ("Vendor", "Amount", "Tax amount - estimated"):
        with pytest.raises(Pause):
            review_values(
                [*labels[:6], replacement, *labels[7:]], list(values.values()), values
            )
