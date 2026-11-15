# A5.1 verification

Issue: [#39](https://github.com/light-piece/isaaclares-it401-final-project-example/issues/39).
Branch: `isaaclares-it401-a5`; A4 baseline:
`39f687dd98957aec8a353df561c7f1ba4db93a0b`.

- Red/green Flask-client tracer: failed on absent generation model, then passed
  with real retained retrieval, Gemini request construction, validation and storage.
- A second red/green check rejected ambiguous duplicate JSON keys.
- `python -m pytest tests/test_evidence_summary.py -q`: **32 passed**. Cases cover
  stored provenance/reopening; retained revisions and saved change framing;
  malformed JSON, duplicate/unexpected/missing fields, wrong types/status/length;
  unknown source/field and wrong excerpts; unavailable guidance; unsuitable/empty
  context and bounds with no provider call; missing key, quota, HTTP errors,
  timeout/network, empty/refused/truncated and unexpected provider failures;
  browser isolation, mismatched run/brief and incomplete investigations; escaped
  rendering; database read failure and write rollback preserving previous output.
- `python -m pytest tests/test_incident_investigations.py tests/test_a4_search.py tests/test_persisted_bind_reviews.py -q`:
  **61 passed** (A4 search, investigation/revisions/history and saved-review checks).
- `python -m pytest -q`: **203 passed** in 16.22 seconds. SQLite and controlled
  external services; this is not MySQL or live-generation proof.
- Python `compileall` for configuration/models/routes/services and `git diff --check`:
  passed. No static typechecking configuration or typecheck command is present;
  compilation is a syntax check, not a substitute for typechecking.
- Controlled-provider page rendered from the actual Flask response and inspected
  in headless Chrome. Corrected an inherited investigation-grid layout; final
  emulated viewport/scroll widths: **390/390** and **1440/1440**. Summary content,
  references and native structured-output disclosure wrap in the mobile layout.
  Preview images are temporary checks, not submission screenshots or live evidence.

Only provider transport is substituted during summary tests; database failure
tests inject SQLAlchemy boundary failures. No application service reports a fake
success. The safe-rendering case intentionally accepts a script-shaped text claim
with an exact citation and demonstrates escaping; this also illustrates that
excerpt matching cannot establish semantic entailment or factual correctness.

Configuration presence was inspected without exposing values: `GEMINI_API_KEY`
absent; `DATABASE_URL` present. A read-only `SELECT 1` against configured MySQL
failed both inside the sandbox and on the permitted connectivity check. No schema
or production data was modified by those checks. Real Gemini calls, project
eligibility/quota, actual MySQL table creation/persistence, live claim-quality
evaluation and submission screenshots remain **unverified**. Release ticket #42
owns that proof; a coding subscription is not treated as runtime funding.

Default model documentation was checked against Google's current pricing and
capability pages (linked in README): Gemini 3.5 Flash-Lite supports structured
output and lists free input/output; per-project availability is not guaranteed.
Billing must remain disabled on the dedicated project. No paid fallback exists.

Guidance synthesis (#40), deduplicated reuse/regeneration (#41), and release
evidence (#42) remain outside this initial incident-summary slice.

## Standards review

Independent Standards review of the implementation against the starting A4 commit:
**0 findings**. No documented-standard violations or actionable baseline smells.
Domain vocabulary, manual review boundaries and ADR 0005 retained snapshots are
preserved; provider transport, coordination and output contract remain separate.

## Spec review

Independent Spec review against GitHub issue #39: **0 findings**. Owned completed
retrieval, bounded retained context, Gemini transport, structured validation, atomic
provenance storage, escaped rendering, reopening and failures are covered. Missing
live/MySQL proof is disclosed as permitted by #39 and assigned to release #42.

Review totals: Standards **0**, Spec **0**; no outstanding issue on either axis.
The 32 summary tests passed again after the final layout correction.
