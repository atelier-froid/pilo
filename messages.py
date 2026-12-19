"""Preserve French alert text and named fields across replay transactions."""

from typing import Self


def money(cents: int, lang: str = "fr") -> str:
    units, remainder = divmod(abs(cents), 100)
    sign = "−" if cents < 0 else ""
    if lang == "en":
        return f"{sign}€{units:,}.{remainder:02d}"
    formatted = f"{units:,}".replace(",", " ")
    return f"{sign}{formatted},{remainder:02d} €"


class Alert(str):
    """Only the template and its optional controlled label are translatable."""

    template: str
    fields: dict[str, str]
    price: int | None

    def __new__(cls, template: str, *, price: int | None = None, **fields: str) -> Self:
        alert = super().__new__(
            cls,
            template.format(price=money(price) if price is not None else "", **fields),
        )
        alert.price = price
        alert.template = template
        alert.fields = fields
        return alert

    def __getnewargs_ex__(self) -> tuple[tuple[str], dict[str, object]]:
        # Reconstruct from the template when a transaction copies the workspace.
        return (self.template,), dict(self.fields, price=self.price)
