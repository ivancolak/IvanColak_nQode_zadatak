import csv
from pathlib import Path

from expense_pipeline.gemini import AIServiceError
from expense_pipeline.loading import load_claims, load_policy
from expense_pipeline.models import Decision
from expense_pipeline.pipeline import process_claims, write_results

ROOT = Path(__file__).parent.parent


class UnavailableAnalyzer:
    def analyze(self, claim, document_text):
        raise AIServiceError("503")


def test_failed_claims_go_to_manual_review_without_stopping_the_run(tmp_path):
    claims = load_claims(ROOT / "claims.csv")[:2]
    claims[1] = claims[1].model_copy(update={"document": "missing.pdf"})

    results = process_claims(
        claims, ROOT / "documents", load_policy(ROOT / "policy.yaml"), UnavailableAnalyzer()
    )
    write_results(results, tmp_path / "results.csv")

    assert [result.decision for result in results] == [Decision.MANUAL_REVIEW] * 2
    with (tmp_path / "results.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert list(rows[0]) == ["id", "category", "amount_eur", "decision", "reasoning"]
    assert rows[0]["amount_eur"] == "22.00"
