"""Extra synthetic layouts for regression checks, independent of the paired benchmark."""

from io import BytesIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory, mkdtemp

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from scripts.generate import generate
from worktwin.extraction.invoice import extract

NAMES = {
    "vendor": "Supplier",
    "invoice_number": "Invoice No.",
    "invoice_date": "Date issued",
    "due_date": "Due by",
    "currency": "Invoice currency",
    "subtotal": "Net amount",
    "tax": "Tax",
    "total": "Grand total",
    "purchase_order": "PO no.",
    "description": "Item description",
}


def document(fields, layout, seed=0, extra=""):
    output = BytesIO()
    c = Canvas(output, pagesize=A4, invariant=1)
    c.setFont("Helvetica", 12)
    c.drawString(45, 790, "SYNTHETIC / TEST ONLY")
    keys = list(fields)
    Random(seed).shuffle(keys)
    for i, key in enumerate(keys):
        label = NAMES[key].upper() + ":"
        value = fields[key] or "-"
        y = 680 - i * 49
        if layout == "compact":
            c.setFont("Helvetica", 11)
            c.drawString(45, y, f"{label} {value}")
        elif layout == "stacked":
            x = 45 + (i % 2) * 260
            y = 680 - (i // 2) * 84
            c.setFont("Helvetica-Bold", 10)
            c.drawString(x, y, label)
            c.setFont("Helvetica", 10)
            c.drawString(x + 2, y - 20, value)
        elif layout == "columns":
            x = 30 + (i % 2) * 275
            y = 680 - (i // 2) * 90
            c.setFont("Helvetica", 8)
            c.drawString(x, y, label)
            c.drawString(x + 125, y, value)
        else:
            raise ValueError("Unknown fixture layout")
    if extra:
        c.drawString(45, 90, extra)
    c.save()
    return output.getvalue()


def main():
    root = Path("artifacts")
    root.mkdir(exist_ok=True)
    samples = Path(mkdtemp(dir=root, prefix="layout-check-"))
    with TemporaryDirectory() as folder:
        base = Path(folder)
        rows = generate(base, 200)
        for i, row in enumerate(rows):
            fields = row["expected"]
            if extract((base / row["file"]).read_bytes()) != {
                "fields": fields,
                "issues": [],
            }:
                raise ValueError(f"Original layout mismatch at sample {i}")
            if i >= 30:
                continue
            for layout in ("compact", "stacked", "columns"):
                content = document(fields, layout, i)
                if extract(content) != {"fields": fields, "issues": []}:
                    raise ValueError(f"{layout} mismatch at sample {i}")
                (samples / f"{layout}-{fields['invoice_number']}.pdf").write_bytes(
                    content
                )
    print(f"All 290 PDFs matched. Extra samples for manual upload are in {samples}.")


if __name__ == "__main__":
    main()
