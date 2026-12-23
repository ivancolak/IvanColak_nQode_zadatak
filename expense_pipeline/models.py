"""Data models shared by the pipeline steps."""

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Category(StrEnum):
    MEAL = "meal"
    TRANSPORT = "transport"
    ACCOMMODATION = "accommodation"
    EQUIPMENT = "equipment"
    SOFTWARE = "software"
    SERVICES = "services"
    OTHER = "other"


class Decision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class Claim(BaseModel):
    """One row of claims.csv."""

    model_config = ConfigDict(frozen=True)

    id: int
    employee: str
    submitted_date: date
    amount_eur: Decimal
    description: str
    document: str


class Policy(BaseModel):
    """Expense limits from policy.yaml. Unknown keys are errors, so typos cannot go unnoticed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    currency: str
    meal_limit: Decimal = Field(gt=0)
    client_meal_limit: Decimal = Field(gt=0)
    accommodation_limit_per_night: Decimal = Field(gt=0)
    review_threshold: Decimal = Field(gt=0)
    review_threshold_categories: frozenset[Category]
