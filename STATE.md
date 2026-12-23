# State

Plan: [PLAN.md](PLAN.md)

**Deadline:** 2026-12-23 22:00
**Current phase:** implementation, all steps done, ready for submission

## Steps

- [x] 1. Project setup
- [x] 2. Input loading
- [x] 3. AI analysis
- [x] 4. Policy engine
- [x] 5. Command line and output
- [x] 6. Result review and committed `results.csv`
- [x] 7. README
- [ ] Submission: public repository, final commit pushed, form sent
- [ ] After submission: discuss and delete the API key, and why graders do not need it

## Needed before the full run

- [x] Plan approved
- [x] Gemini API key in `.env`
- [x] Empty public GitHub repository

## Findings

- 40 claims and 40 PDFs, each one page with a text layer; all amounts are in EUR.
- The data contains duplicates submitted under different file names, so duplicates must be
  detected by content.
- `gemini-flash-lite-latest` exists only in the `v1beta` API and currently resolves to
  `gemini-3.5-flash-lite`, so that exact version is used.
- The AI analysis was tried on 12 varied claims. All facts and judgments were correct, and two
  real HTTP 503 errors were retried successfully.
- First full run: 40 rows (22 approved, 12 manual review, 6 rejected) in about 2.5 minutes.
  `results.csv` is committed after the review in step 6.
- Repeating the run without the cache exposed one unstable result: a vague description was once
  treated as contradicting its document (rejected instead of manual review). The prompt now
  says that a vague claim cannot contradict a document. Afterwards two independent full runs
  gave the same 40 categories, amounts and decisions, all matching a check against the
  documents, and five difficult claims were stable in five repeats each.
