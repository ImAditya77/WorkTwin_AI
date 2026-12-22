"""Reproducible synthetic documents. Labels live outside the browser and API roots."""

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from random import Random

from faker import Faker
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from worktwin.schemas.invoice import LABELS, Invoice


def generate(root=Path("data"), count=200):
    rng = Random(27)
    fake = Faker("en_US")
    fake.seed_instance(27)
    answers = []
    for i in range(count):
        layout = i % 5
        issued = date(2026, 1, 1) + timedelta(days=rng.randrange(300))
        subtotal = Decimal(rng.randrange(1000, 500000)) / 100
        tax = (subtotal * Decimal("0.18")).quantize(Decimal(".01"))
        invoice = Invoice(
            vendor=fake.company(),
            invoice_number=f"WT-{i + 1001}",
            invoice_date=issued,
            due_date=issued + timedelta(days=30),
            currency=["INR", "EUR", "USD"][i % 3],
            subtotal=subtotal,
            tax=tax,
            total=subtotal + tax,
            purchase_order=f"PO-{500 + i}" if i % 2 else "",
            description="Design services" if i % 3 else "",
        )
        split = "held-out" if layout == 4 else "development"
        dest = root / "synthetic_invoices" / split / f"{invoice.invoice_number}.pdf"
        dest.parent.mkdir(parents=True, exist_ok=True)
        fields = invoice.values_for_form()
        answers.append(
            {
                "file": dest.relative_to(root).as_posix(),
                "template": layout + 1,
                "expected": fields,
            }
        )
        c = Canvas(str(dest), pagesize=A4, invariant=1)
        color = ["#153849", "#176459", "#583D77", "#294E94", "#923F28"][layout]
        c.setFillColor(color)
        c.rect(0, 730, 596, 112, fill=1, stroke=0)
        c.setFillColor("white")
        c.setFont("Helvetica-Bold", 27)
        c.drawString(44, 780, "INVOICE")
        c.setFont("Helvetica", 11)
        c.drawRightString(550, 784, "SYNTHETIC  /  TEST ONLY")
        order = list(fields)
        order = order[layout:] + order[:layout]
        for n, k in enumerate(order):
            col = n % 2 if layout in (1, 3) else 0
            row = n // 2 if layout in (1, 3) else n
            x = 44 + 260 * col
            y = 680 - row * (96 if layout in (1, 3) else 58)
            c.setFillColor(color)
            c.setFont("Helvetica", 10)
            c.drawString(x, y, LABELS[k])
            c.setFont("Helvetica-Bold", 12)
            value = fields[k] or "-"
            if c.stringWidth(value, "Helvetica-Bold", 12) > 240:
                c.setFont("Helvetica-Bold", 9)
            if layout in (2, 4):
                c.drawRightString(550, y, value)
            else:
                c.drawString(x, y - 19, value)
        c.save()
    labels = root / "evaluation" / "labels.json"
    labels.parent.mkdir(parents=True, exist_ok=True)
    labels.write_text(json.dumps(answers, indent=2), encoding="utf-8")
    return answers


if __name__ == "__main__":
    print(f"Generated {len(generate())} synthetic invoices.")
