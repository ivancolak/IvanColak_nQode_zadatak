"""Data models shared by the pipeline steps."""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

# Exact decimal in Python, plain number in the JSON schema sent to the AI model.
Money = Annotated[Decimal, WithJsonSchema({"type": "number"})]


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


class DocumentType(StrEnum):
    INVOICE = "invoice"
    RECEIPT = "receipt"
    TICKET = "ticket"
    CREDIT_NOTE = "credit_note"


class TransportType(StrEnum):
    PUBLIC = "public"
    TAXI = "taxi"
    OTHER = "other"
    NOT_TRANSPORT = "not_transport"


class DescriptionMatch(StrEnum):
    MATCHES = "matches"
    CONTRADICTS = "contradicts"


class BusinessPurpose(StrEnum):
    CLEAR = "clear"
    UNCLEAR = "unclear"
    DOUBTFUL = "doubtful"


class LineItem(BaseModel):
    description: str
    amount: Money = Field(description="Line total, not the unit price")
    category: Category
    is_alcohol: bool
    is_personal: bool


class DocumentAnalysis(BaseModel):
    """Facts and judgments returned by the AI model. It contains no decision on purpose."""

    document_type: DocumentType
    document_number: str
    vendor: str
    currency: str = Field(description="ISO 4217 code")
    total_amount: Money
    line_items: list[LineItem] = Field(min_length=1)
    nights: int | None = Field(description="Total nights stayed, null if not a hotel stay")
    transport_type: TransportType
    client_name: str | None = Field(description="Client named in the claim description")
    description_match_reason: str
    description_match: DescriptionMatch
    business_purpose_reason: str
    business_purpose: BusinessPurpose


class ClaimResult(BaseModel):
    """One row of results.csv."""

    id: int
    category: Category
    amount_eur: Decimal
    decision: Decision
    reasoning: str
