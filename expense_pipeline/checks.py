"""Checks that do not depend on the policy: AI output consistency and duplicate documents."""

import re
from collections.abc import Mapping
from decimal import Decimal

from expense_pipeline.models import DocumentAnalysis


def find_inconsistency(analysis: DocumentAnalysis, document_text: str) -> str | None:
    """Describe why the extracted amounts cannot be trusted, or return None if they can."""
    total = analysis.total_amount
    if not _amount_is_printed(total, document_text):
        return f"The extracted total of {total:.2f} was not found in the document"
    items_total = sum(item.amount for item in analysis.line_items)
    if items_total != total:
        return f"The line items add up to {items_total:.2f}, but the document total is {total:.2f}"
    return None


def find_duplicates(
    texts: Mapping[int, str], analyses: Mapping[int, DocumentAnalysis]
) -> dict[int, list[int]]:
    """Map each claim id to the other claims that submitted the same document.

    Documents are the same if their text is identical, or if the vendor, document number and
    total all match (for example, a second scan of one receipt).
    """
    text_keys = {id_: " ".join(text.split()).casefold() for id_, text in texts.items()}
    identity_keys = {
        id_: (a.vendor.casefold(), a.document_number.casefold(), a.total_amount)
        for id_, a in analyses.items()
        if a.document_number
    }
    duplicates = {}
    for id_ in texts:
        others = [
            other
            for other in texts
            if other != id_
            and (
                text_keys[other] == text_keys[id_]
                or (id_ in identity_keys and identity_keys[id_] == identity_keys.get(other))
            )
        ]
        if others:
            duplicates[id_] = others
    return duplicates


def _amount_is_printed(amount: Decimal, text: str) -> bool:
    """Compare digits only, so 1,234.50 and 1.234,50 are both recognised."""
    printed = {re.sub(r"\D", "", number) for number in re.findall(r"\d[\d.,]*", text)}
    cents = f"{abs(amount):.2f}".replace(".", "")
    return cents in printed or (cents.endswith("00") and cents[:-2] in printed)
