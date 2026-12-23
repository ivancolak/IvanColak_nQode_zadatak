from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from expense_pipeline.checks import find_duplicates, find_inconsistency
from expense_pipeline.loading import load_policy
from expense_pipeline.models import Category, Claim, Decision, DocumentAnalysis
from expense_pipeline.policy_engine import decide

POLICY = load_policy(Path(__file__).parent.parent / "policy.yaml")


def item(category, amount, **flags):
    defaults = {"description": "Item", "is_alcohol": False, "is_personal": False}
    return defaults | {"category": category, "amount": amount} | flags


def analysis(*items, **overrides):
    values = {
        "document_type": "receipt",
        "document_number": "1/2026",
        "vendor": "Vendor",
        "currency": "EUR",
        "total_amount": sum(Decimal(i["amount"]) for i in items),
        "line_items": items,
        "nights": None,
        "transport_type": "not_transport",
        "client_name": None,
        "description_match_reason": "It matches.",
        "description_match": "matches",
        "business_purpose_reason": "It is for work.",
        "business_purpose": "clear",
    }
    return DocumentAnalysis.model_validate(values | overrides)


def run(document, claimed=None, **kwargs):
    claim = Claim(
        id=1,
        employee="Test",
        submitted_date=date(2026, 12, 1),
        amount_eur=document.total_amount if claimed is None else Decimal(claimed),
        description="Test",
        document="test.pdf",
    )
    return decide(claim, document, POLICY, **kwargs)


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        (analysis(item("meal", "30.00")), Decision.APPROVED),
        (analysis(item("meal", "30.01")), Decision.REJECTED),
        (analysis(item("meal", "80.00"), client_name="Beta"), Decision.APPROVED),
        (analysis(item("meal", "80.01"), client_name="Beta"), Decision.REJECTED),
        (analysis(item("accommodation", "240"), nights=2), Decision.APPROVED),
        (analysis(item("accommodation", "300"), nights=2), Decision.REJECTED),
        (analysis(item("equipment", "200.00")), Decision.APPROVED),
        (analysis(item("software", "200.01")), Decision.MANUAL_REVIEW),
    ],
)
def test_limits(document, expected):
    assert run(document).decision == expected


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        (analysis(item("meal", "9", is_alcohol=True)), Decision.REJECTED),
        (analysis(item("other", "9", is_personal=True)), Decision.REJECTED),
        (analysis(item("equipment", "9"), description_match="contradicts"), Decision.REJECTED),
        (analysis(item("services", "9"), business_purpose="unclear"), Decision.MANUAL_REVIEW),
        (
            analysis(item("transport", "9"), transport_type="taxi", business_purpose="doubtful"),
            Decision.MANUAL_REVIEW,
        ),
        (
            analysis(item("transport", "9"), transport_type="public", business_purpose="unclear"),
            Decision.APPROVED,
        ),
        (analysis(item("equipment", "-20")), Decision.MANUAL_REVIEW),
    ],
)
def test_ai_judgments_lead_to_decisions(document, expected):
    assert run(document).decision == expected


def test_amount_mismatch_is_rejected_and_reports_the_document_amount():
    result = run(analysis(item("transport", "10"), transport_type="public"), claimed="30")

    assert result.decision == Decision.REJECTED
    assert result.amount_eur == Decimal(10)


def test_hotel_extras_do_not_count_towards_the_nightly_limit():
    result = run(analysis(item("accommodation", "110"), item("meal", "20"), nights=1))

    assert result.decision == Decision.APPROVED
    assert result.category == Category.ACCOMMODATION


def test_review_required_by_policy_wins_over_a_violation():
    result = run(analysis(item("meal", "50")), duplicate_ids=[7])

    assert result.decision == Decision.MANUAL_REVIEW
    assert "#7" in result.reasoning


def test_duplicates_are_found_by_text_or_by_document_identity():
    original = analysis(item("meal", "18"))
    unrelated = analysis(item("meal", "18"), document_number="2/2026")

    duplicates = find_duplicates(
        texts={1: "Receipt 1", 2: "Receipt  1", 3: "Receipt 1, rescanned", 4: "Receipt 2"},
        analyses={1: original, 3: original, 4: unrelated},
    )

    assert duplicates == {1: [2, 3], 2: [1], 3: [1]}


def test_unreliable_amounts_are_detected():
    document = analysis(item("meal", "1234.50"))

    assert find_inconsistency(document, "TOTAL 1,234.50 EUR") is None
    assert find_inconsistency(document, "TOTAL 99.00 EUR") is not None
    assert find_inconsistency(
        analysis(item("meal", "10"), total_amount="12"), "10.00 TOTAL 12.00"
    )
