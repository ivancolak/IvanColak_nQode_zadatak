"""Loads the pipeline inputs: claims, PDF documents and the expense policy."""

import csv
from pathlib import Path

import yaml
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from expense_pipeline.models import Claim, Policy


class DocumentError(Exception):
    """A claim's document is missing or its text cannot be read."""


def load_claims(path: Path) -> list[Claim]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return [Claim.model_validate(row) for row in csv.DictReader(file)]


def load_policy(path: Path) -> Policy:
    return Policy.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def load_document_text(path: Path) -> str:
    try:
        text = "\n".join(page.extract_text() for page in PdfReader(path).pages).strip()
    except (OSError, PyPdfError) as error:
        raise DocumentError(f"Cannot read {path.name}: {error}") from error
    if not text:
        raise DocumentError(f"{path.name} contains no readable text")
    return text
