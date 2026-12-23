# AI expense pipeline

Reviews 40 expense claims against the company policy and writes a category, EUR amount,
decision and explanation for each one to [results.csv](results.csv).

**Result of the committed run:** 22 `APPROVED`, 12 `MANUAL_REVIEW`, 6 `REJECTED`.

## How to run

Requires Python 3.12+ (tested on 3.13) and a free Gemini API key from
[Google AI Studio](https://aistudio.google.com/api-keys).

**1. Install**

```bash
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# macOS / Linux
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**2. Set the API key:** copy `.env.example` to `.env` and fill in `GEMINI_API_KEY=your_key`.
Git ignores `.env`.

**3. Run**

```bash
# Windows (PowerShell)
.venv\Scripts\python -m expense_pipeline

# macOS / Linux
.venv/bin/python -m expense_pipeline
```

This takes about 4 minutes because requests are paced for the free tier, and it overwrites
`results.csv`. To run the tests, use `-m pytest` in place of `-m expense_pipeline`; they need no API key.

## AI model

**Google Gemini `gemini-3.5-flash-lite`**: it is free, its limits cover 40 documents, it returns
structured JSON, and it handled these documents reliably. The version is pinned, because the
`-latest` alias could change results without notice.

## How it reaches a decision

**The AI interprets the document; code applies the policy.**

1. **Read:** the text is extracted from the PDF.
2. **Interpret (AI):** one request per document returns the total, line items and their
   categories, and judges whether items are alcohol or personal, whether the document fits the
   claim, and whether the business purpose is clear. The AI does not see the claimed amount, so
   it cannot simply copy it.
3. **Verify (code):** the total must be printed on the document and equal the sum of the line
   items. Duplicates are found by content, not by file name.
4. **Decide (code):** the first matching group wins.

| Order | Decision | When |
|---|---|---|
| 1 | `MANUAL_REVIEW` | Duplicate, credit note, foreign currency, or an amount that failed verification |
| 2 | `REJECTED` | Clear violation: alcohol, personal expense, over a meal or hotel limit, wrong amount, wrong item |
| 3 | `MANUAL_REVIEW` | Equipment, software or services over 200 EUR, or unclear business purpose |
| 4 | `APPROVED` | Everything else |

Limits are in [policy.yaml](policy.yaml), the prompt is in
[analysis.py](expense_pipeline/analysis.py) and the rules are in
[policy_engine.py](expense_pipeline/policy_engine.py).

### Unclear cases

Where the policy leaves room for interpretation, a **clear violation is rejected**, while
**missing or doubtful information goes to a person**.

| Case | Example | Decision |
|---|---|---|
| Claimed amount differs from the document | #13: claimed 30 EUR, ticket shows 10 EUR | `REJECTED` |
| Document shows a different item | #10: claimed a headset, bought a game controller and a video game | `REJECTED` |
| Purpose is missing | #11 "misc", #29 "Expenses" | `MANUAL_REVIEW` |
| Purpose is doubtful | #33: taxi to a "business meeting" on Saturday at 03:10 | `MANUAL_REVIEW` |
| Hotel bill with extras | #17: 140 EUR in total, but the room is 110 EUR per night | `APPROVED` |

`amount_eur` is always the document total, not the claimed amount, unless the document cannot be
processed or is in a foreign currency.

### Rate limits and errors

- At most 12 requests per minute (the free tier allows about 15); change it with `--rpm`.
- Temporary errors (429, 5xx, network) are retried up to 6 times with increasing delays.
- If a document still fails, its claim goes to `MANUAL_REVIEW` and the run continues.
- AI answers are cached in `.cache/`, so an interrupted run resumes where it stopped.

## What I would improve with more time

- Read scanned documents by sending the PDF itself to the model; now they go to manual review.
- Convert foreign currencies using the exchange rate on the document date.
- Add a simple screen where a reviewer resolves `MANUAL_REVIEW` claims, and use those
  corrections as new test cases.

## Bonus: protecting against regressions

1. **Reference set:** store the human-approved category, amount and decision for these 40 claims,
   and add every mistake found later.
2. **Compare on every change** to the prompt, model or rules: run without the cache and compare
   those three fields. Explanations may be worded differently.
3. **Repeat the run** several times, because AI answers can vary.
4. **Block the change** if a claim that should be rejected or reviewed becomes `APPROVED`, or if
   decisions differ between runs. A person reviews any other difference.

This already proved useful: a manual repeat run showed claim #11 ("misc") switching between
`MANUAL_REVIEW` and `REJECTED`. After a prompt clarification, two full runs gave identical
categories, amounts and decisions for all 40 claims.
