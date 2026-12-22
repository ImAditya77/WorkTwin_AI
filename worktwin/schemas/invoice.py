from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Name = Annotated[str, Field(min_length=1, max_length=100)]


class Invoice(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    vendor: Name
    invoice_number: Name
    invoice_date: date
    due_date: date
    currency: Literal["INR", "USD", "EUR"]
    subtotal: Money
    tax: Money
    total: Money
    purchase_order: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def validate_terms(self):
        if self.due_date < self.invoice_date:
            raise ValueError("Due date precedes invoice date")
        if self.subtotal + self.tax != self.total:
            raise ValueError("Total must equal subtotal plus tax")
        return self

    def values_for_form(self):
        return {
            k: format(v, ".2f") if isinstance(v, Decimal) else str(v)
            for k, v in self.model_dump().items()
        }

    def key(self):
        return tuple(
            " ".join(s.casefold().split()) for s in (self.vendor, self.invoice_number)
        )


LABELS = dict(
    zip(
        Invoice.model_fields,
        [
            "Vendor name",
            "Invoice number",
            "Invoice date",
            "Due date",
            "Currency",
            "Subtotal",
            "Tax amount",
            "Total amount",
            "Purchase order",
            "Description",
        ],
        strict=True,
    )
)
