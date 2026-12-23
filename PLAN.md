# Plan: AI expense-processing pipeline

Status: **approved**. Progress is tracked in [STATE.md](STATE.md).

## Goal

Read `claims.csv`, the PDF documents and the expense policy, and write `results.csv`
(`id, category, amount_eur, decision, reasoning`) with one row per claim.

## Core idea

**The AI interprets; code enforces the policy.**

| Step | Done by | Why |
|---|---|---|
| Extract text from PDF | `pypdf` | All supplied PDFs have a text layer, so OCR is unnecessary |
| Extract facts: total, line items, nights, document number | AI | Layouts and wording vary |
| Judge meaning: item categories, alcohol, personal items, client name, business purpose, whether the description fits the document | AI | Needs language understanding |
| Check the AI output against the document text and arithmetic | Code | Catches extraction errors |
| Find duplicates | Code | Needs a view across all claims |
| Apply limits and choose the decision | Code | Must be exact, repeatable and testable |
| Write the reasoning | Code, including the AI's rationale for judgment calls | The explanation always matches the actual decision |

## Technology

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.13 | Fast to build, strong PDF and AI libraries |
| AI model | Gemini `gemini-3.5-flash-lite` | Free, with limits that comfortably cover 40 documents. Pinned instead of `gemini-flash-lite-latest` so the model cannot change unnoticed |
| AI client | `google-genai` | Official SDK with structured JSON output |
| Validation | `pydantic` | One schema for both the AI response and the code |
| Policy | `policy.yaml` | Limits can change without code changes |
| Tests | `pytest` | Rules, retries and duplicates are tested without API calls |
| Interface | Command line | Sufficient for the assignment |

No agent framework, database or web UI: they add complexity without improving the results.

## Decision rules

Checked in this order; the first matching group decides.

1. **MANUAL_REVIEW, required by policy or unreliable amounts:** duplicate document (every
   copy), credit note, non-EUR currency, inconsistent or failed AI output. Amounts come first
   so that an extraction error can never cause a rejection.
2. **REJECTED, clear violation:** alcohol, personal expense, amount mismatch, meal or
   nightly accommodation limit exceeded, document contradicts the description.
3. **MANUAL_REVIEW, needs a person:** equipment/software/services over 200 EUR, unclear
   or doubtful business purpose.
4. **APPROVED:** everything else.

Interpretations of points the policy leaves open:

- A clear violation is rejected; missing or doubtful information goes to a person.
- `amount_eur` is the document total, not the claimed amount.
- Accommodation limits apply to room cost per night, not to other items on the hotel bill.
- Room rental for meetings and coworking count as `services`, not `accommodation`.
- Public transport is exempt from the business-purpose check, but not from the amount,
  duplicate and credit-note checks.
- Any alcohol rejects the whole claim, because the output has no partial approval.

## Reliability

- One AI request per document, paced below 15 requests per minute.
- Retry with exponential backoff and jitter on HTTP 429, 5xx and network errors.
- Valid AI responses are cached locally, so an interrupted run can resume. The cache key
  covers the model, prompt and input.
- If one document still fails, its row becomes `MANUAL_REVIEW` and the run continues.
- Document text is passed to the model as untrusted data, not as instructions.
- The API key is read from `.env`, which is git-ignored.

## Implementation steps

Each step is one commit.

| # | Step | Done when |
|---|---|---|
| 1 | Project setup: plan, state, dependencies, input data, `.gitignore`, `.env.example` | Clean install works; no secret is tracked |
| 2 | Input loading: claims, PDF text, policy, data models | All 40 claims load with their document text |
| 3 | AI analysis: prompt, schema, rate limiter, retries, cache | Tests cover 429/503 recovery; a real document is analysed |
| 4 | Policy engine: validation, duplicates, decisions, reasoning | Tests cover every rule and its boundary values |
| 5 | Command line and `results.csv` output | Full run gives 40 valid rows |
| 6 | Review of all 40 results; prompt fixes; committed `results.csv` | Every decision checked against its document |
| 7 | README, including the regression-protection bonus | All required sections present |

Prompt fixes in step 6 must be general rules, never special cases for a claim or file.
