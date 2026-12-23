"""Applies the expense policy to analysed claims. All decisions are made here, not by the AI."""

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from typing import NamedTuple

from expense_pipeline.models import (
    BusinessPurpose,
    Category,
    Claim,
    ClaimResult,
    Decision,
    DescriptionMatch,
    DocumentAnalysis,
    DocumentType,
    Policy,
    TransportType,
)


class ReviewReason(NamedTuple):
    problem: str
    check: str  # Completes the sentence "The reviewer should check ..."


def decide(
    claim: Claim,
    analysis: DocumentAnalysis,
    policy: Policy,
    duplicate_ids: Sequence[int] = (),
    inconsistency: str | None = None,
) -> ClaimResult:
    """Decide one claim. The first group of rules that finds a problem determines the outcome."""
    totals = _totals_by_category(analysis)
    category = max(totals, key=lambda name: abs(totals[name]))
    # A foreign amount cannot be reported as EUR, so the claimed amount is used until reviewed.
    in_policy_currency = analysis.currency.upper() == policy.currency
    amount = analysis.total_amount if in_policy_currency else claim.amount_eur

    def result(decision: Decision, reasoning: str) -> ClaimResult:
        return ClaimResult(
            id=claim.id,
            category=category,
            amount_eur=amount,
            decision=decision,
            reasoning=reasoning,
        )

    if reasons := _mandatory_review_reasons(analysis, policy, duplicate_ids, inconsistency):
        return result(Decision.MANUAL_REVIEW, _review_text(reasons))
    if violations := _violations(claim, analysis, policy, category, totals):
        return result(Decision.REJECTED, " ".join(violations[:2]))
    if reasons := _uncertainties(analysis, policy, category, totals):
        return result(Decision.MANUAL_REVIEW, _review_text(reasons))
    return result(Decision.APPROVED, _approval_text(analysis, policy, category, totals))


def review_unprocessed(claim: Claim, problem: str) -> ClaimResult:
    """Send a claim to a person because it could not be processed automatically."""
    reason = ReviewReason(
        problem, "the document by hand; the category is unknown and the amount is the claimed one"
    )
    return ClaimResult(
        id=claim.id,
        category=Category.OTHER,
        amount_eur=claim.amount_eur,
        decision=Decision.MANUAL_REVIEW,
        reasoning=_review_text([reason]),
    )


def _mandatory_review_reasons(
    analysis: DocumentAnalysis,
    policy: Policy,
    duplicate_ids: Sequence[int],
    inconsistency: str | None,
) -> list[ReviewReason]:
    """Cases the policy sends to review, or where amounts are not reliable enough to judge."""
    reasons = []
    if duplicate_ids:
        others = ", ".join(f"#{id_}" for id_ in duplicate_ids)
        reasons.append(ReviewReason(
            f"The same document ({analysis.vendor}, No. {analysis.document_number}) "
            f"was also submitted in claim {others}",
            "which claim is valid, so the expense is paid only once",
        ))
    if analysis.document_type == DocumentType.CREDIT_NOTE or analysis.total_amount < 0:
        reasons.append(ReviewReason(
            f"This is a credit note for {_money(analysis.total_amount)}",
            "whether the original purchase was reimbursed and the refund must be deducted",
        ))
    if analysis.currency.upper() != policy.currency:
        reasons.append(ReviewReason(
            f"The document is in {analysis.currency}, not {policy.currency}",
            "the exchange rate and the converted amount",
        ))
    if inconsistency:
        reasons.append(ReviewReason(inconsistency, "the amounts printed on the document"))
    return reasons


def _violations(
    claim: Claim,
    analysis: DocumentAnalysis,
    policy: Policy,
    category: Category,
    totals: dict[Category, Decimal],
) -> list[str]:
    """Clear breaches of the policy, as complete sentences, most important first."""
    violations = []
    if alcohol := [item.description for item in analysis.line_items if item.is_alcohol]:
        violations.append(f"Alcohol is not reimbursed: {', '.join(alcohol)}.")
    if personal := [item.description for item in analysis.line_items if item.is_personal]:
        violations.append(f"Personal expenses are not reimbursed: {', '.join(personal)}.")
    if claim.amount_eur != analysis.total_amount:
        violations.append(
            f"The claimed amount of {_money(claim.amount_eur)} does not match "
            f"the document total of {_money(analysis.total_amount)}."
        )
    if category == Category.MEAL and totals[category] > _meal_limit(analysis, policy):
        violations.append(
            f"The meal total of {_money(totals[category])} exceeds "
            f"the {_meal_limit_text(analysis, policy)}."
        )
    nightly_rate = _nightly_rate(analysis, totals)
    if nightly_rate and nightly_rate > policy.accommodation_limit_per_night:
        violations.append(
            f"The room costs {_money(nightly_rate)} per night, which exceeds the limit "
            f"of {_money(policy.accommodation_limit_per_night)} per night."
        )
    if analysis.description_match == DescriptionMatch.CONTRADICTS:
        violations.append(_sentence(analysis.description_match_reason))
    return violations


def _uncertainties(
    analysis: DocumentAnalysis,
    policy: Policy,
    category: Category,
    totals: dict[Category, Decimal],
) -> list[ReviewReason]:
    """Cases without a clear breach that still need a person's judgment."""
    reasons = []
    total = analysis.total_amount
    if category in policy.review_threshold_categories and total > policy.review_threshold:
        reasons.append(ReviewReason(
            f"The {category} expense of {_money(total)} is above "
            f"the {_money(policy.review_threshold)} automatic approval limit",
            "whether the purchase was needed and authorised",
        ))
    if Category.ACCOMMODATION in totals and not analysis.nights:
        reasons.append(ReviewReason(
            "The number of nights is not stated on the document",
            f"that the room cost at most {_money(policy.accommodation_limit_per_night)} per night",
        ))
    meals = totals.get(Category.MEAL, Decimal(0))
    if category != Category.MEAL and meals > _meal_limit(analysis, policy):
        reasons.append(ReviewReason(
            f"The document also includes {_money(meals)} for meals",
            f"that no single meal exceeded the {_meal_limit_text(analysis, policy)}",
        ))
    purpose_matters = analysis.transport_type != TransportType.PUBLIC
    if purpose_matters and analysis.business_purpose != BusinessPurpose.CLEAR:
        reasons.append(ReviewReason(
            analysis.business_purpose_reason,
            "with the employee what the expense was for and that it was work-related",
        ))
    return reasons


def _approval_text(
    analysis: DocumentAnalysis,
    policy: Policy,
    category: Category,
    totals: dict[Category, Decimal],
) -> str:
    total = _money(analysis.total_amount)
    if category == Category.MEAL:
        rule = f"The meal total of {total} is within the {_meal_limit_text(analysis, policy)}."
    elif category == Category.ACCOMMODATION:
        rule = (
            f"The room costs {_money(_nightly_rate(analysis, totals))} per night, within the limit "
            f"of {_money(policy.accommodation_limit_per_night)} per night."
        )
    elif analysis.transport_type == TransportType.PUBLIC:
        return f"Public transport is always approved, and the claim matches the {total} document."
    elif category in policy.review_threshold_categories:
        rule = (
            f"The {category} expense of {total} is within "
            f"the {_money(policy.review_threshold)} automatic approval limit."
        )
    else:
        rule = f"The {category} expense of {total} matches the claim."
    return f"{rule} {_sentence(analysis.business_purpose_reason)}"


def _review_text(reasons: Sequence[ReviewReason]) -> str:
    problems = "; ".join(reason.problem.rstrip(". ") for reason in reasons)
    checks = "; ".join(reason.check for reason in reasons)
    return f"{problems}. The reviewer should check {checks}."


def _totals_by_category(analysis: DocumentAnalysis) -> dict[Category, Decimal]:
    totals: dict[Category, Decimal] = defaultdict(Decimal)
    for item in analysis.line_items:
        totals[item.category] += item.amount
    return dict(totals)


def _nightly_rate(analysis: DocumentAnalysis, totals: dict[Category, Decimal]) -> Decimal | None:
    if Category.ACCOMMODATION not in totals or not analysis.nights:
        return None
    return totals[Category.ACCOMMODATION] / analysis.nights


def _meal_limit(analysis: DocumentAnalysis, policy: Policy) -> Decimal:
    return policy.client_meal_limit if analysis.client_name else policy.meal_limit


def _meal_limit_text(analysis: DocumentAnalysis, policy: Policy) -> str:
    limit = _money(_meal_limit(analysis, policy))
    if analysis.client_name:
        return f"{limit} limit for a meal with a client ({analysis.client_name})"
    return f"{limit} meal limit"


def _money(amount: Decimal) -> str:
    return f"{amount:.2f} EUR"


def _sentence(text: str) -> str:
    return text.rstrip(". ") + "."
