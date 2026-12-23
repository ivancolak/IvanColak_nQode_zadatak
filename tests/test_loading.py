from decimal import Decimal
from pathlib import Path

import pytest

from expense_pipeline.loading import (
    DocumentError,
    load_claims,
    load_document_text,
    load_policy,
)

ROOT = Path(__file__).parent.parent


def test_every_claim_has_a_readable_document():
    claims = load_claims(ROOT / "claims.csv")

    assert len(claims) == 40
    for claim in claims:
        assert "TOTAL" in load_document_text(ROOT / "documents" / claim.document)


def test_policy_limits_are_loaded():
    policy = load_policy(ROOT / "policy.yaml")

    assert policy.meal_limit == Decimal(30)
    assert policy.review_threshold == Decimal(200)


def test_missing_document_raises_document_error(tmp_path):
    with pytest.raises(DocumentError):
        load_document_text(tmp_path / "missing.pdf")
