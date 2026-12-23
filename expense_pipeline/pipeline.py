"""Runs the whole process: load each document, analyse it, check it, decide."""

import csv
import logging
from collections.abc import Sequence
from pathlib import Path

from expense_pipeline.analysis import ClaimAnalyzer
from expense_pipeline.checks import find_duplicates, find_inconsistency
from expense_pipeline.gemini import AIServiceError
from expense_pipeline.loading import DocumentError, load_document_text
from expense_pipeline.models import Claim, ClaimResult, DocumentAnalysis, Policy
from expense_pipeline.policy_engine import decide, review_unprocessed

logger = logging.getLogger(__name__)


def process_claims(
    claims: Sequence[Claim], documents_dir: Path, policy: Policy, analyzer: ClaimAnalyzer
) -> list[ClaimResult]:
    """Return one result per claim. A claim that cannot be processed goes to manual review."""
    texts: dict[int, str] = {}
    analyses: dict[int, DocumentAnalysis] = {}
    failures: dict[int, str] = {}

    for position, claim in enumerate(claims, start=1):
        logger.info("[%d/%d] Analysing %s", position, len(claims), claim.document)
        try:
            texts[claim.id] = load_document_text(documents_dir / claim.document)
            analyses[claim.id] = analyzer.analyze(claim, texts[claim.id])
        except DocumentError as error:
            logger.error("Claim %d: %s", claim.id, error)
            failures[claim.id] = "The attached document is missing or unreadable"
        except AIServiceError as error:
            logger.error("Claim %d: %s", claim.id, error)
            failures[claim.id] = "The AI service did not return a usable analysis"

    # Duplicates can only be found once every document has been read.
    duplicates = find_duplicates(texts, analyses)

    results = []
    for claim in claims:
        if claim.id in failures:
            results.append(review_unprocessed(claim, failures[claim.id]))
            continue
        analysis = analyses[claim.id]
        inconsistency = find_inconsistency(analysis, texts[claim.id])
        results.append(
            decide(claim, analysis, policy, duplicates.get(claim.id, ()), inconsistency)
        )
    return results


def write_results(results: Sequence[ClaimResult], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=list(ClaimResult.model_fields), lineterminator="\n"
        )
        writer.writeheader()
        for result in results:
            writer.writerow(result.model_dump() | {"amount_eur": f"{result.amount_eur:.2f}"})
