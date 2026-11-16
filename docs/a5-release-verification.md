# A5 release verification

Checked 2026-11-15 on branch `isaaclares-it401-a5`. This record separates the
successful real-provider/MySQL run from the later prompt and validation change.
It does not treat a controlled provider fixture as a live result.

## Current result

The additive schema initialized against the existing local MySQL database, and a
real Gemini structured response was saved and reopened through the Flask summary
route. The successful row used prompt `evidence-synthesis-v4`, schema
`evidence-synthesis-v3`, context `retained-evidence-v2`, and model
`gemini-3.5-flash-lite`. It was generated at `2026-11-16T00:53:57` UTC for public
AWS Incident Case record 1, revision 1, with fictional Change Ticket `CHG-1051`.
The API key value was never printed or committed.

Manual review found that the live output summarized the triggering network change,
replica isolation, recovery amplification, and service impact with exact retained
source excerpts. It correctly marked guidance and scope comparison unavailable for
this incident-only run. However, its `evidence_gaps` section had an empty
limitation, so it did not explicitly say that local applicability remained
unknown. That output was accepted by the earlier schema but did not meet the
explicit-gap requirement.

The validator now rejects every `insufficient_evidence` or `not_applicable`
section without a nonempty explanation, and prompt `evidence-synthesis-v6` tells
the model explicitly to state that local applicability is unknown when local
evidence is absent. Schema version is now `evidence-synthesis-v4`. The original
successful result remains immutable and is labeled **Historical saved summary**
under the new fingerprint. One later real attempt was rejected as invalid output;
a second reached a generic provider-unavailable response. Neither created a row.
The current v6/v4 contract has not yet produced a successful live result.

The current UI’s missing-key path was exercised after those attempts. It showed
the safe configuration error and left the previous MySQL summary visible. A
read-only MySQL query found three saved summary rows with IDs `[1, 2, 3]`; row 3
remained the latest after failed generation attempts. The API key is configured
in the ignored local environment, but this workspace cannot inspect the selected
Google project’s billing setting. The project owner must confirm billing is
disabled before further live calls.

**Domain terminology:** “Evidence Summary” is the UI label for generated content
inside a completed Investigation Brief. It is distinct from the glossary term
“Risk Summary” and does not introduce a separate domain entity, so the glossary
remains unchanged.

## Evidence and commands

| Evidence | Command or artifact | Result |
| --- | --- | --- |
| Additive MySQL initialization | `.venv/bin/flask --app app init-db` | Passed; printed “existing records were preserved.” |
| Focused summary workflow | `.venv/bin/python -m pytest tests/test_evidence_summary.py -q` | 77 passed after adding the empty-limitation rejection case. |
| Full suite | `.venv/bin/python -m pytest -q` | 249 passed in 8.29s after all implementation changes; no skips. |
| Live application flow | `.venv/bin/python scripts/a5_live_verify.py --live` | One actual Gemini response passed the then-current contract, saved to MySQL, and reopened in the same browser-owned Flask client. |
| Current-contract live attempts | `.venv/bin/python scripts/a5_live_verify.py --live --existing-run` | First response rejected for invalid/unsupported output; next response reported provider unavailable. No new output row was saved. |
| Missing-key retention | `.venv/bin/python scripts/a5_capture_release.py` | Passed; the page displayed the missing-key error and preserved the previous saved result. This is a controlled configuration override, not a claim that the real key is absent. |
| Real browser captures | Headless Chrome on current Flask HTTP routes using the owning session | Search, saved summary, and structured output captures are under `docs/screenshots/a5-final-*.png`; the missing-key response is rendered through the real Flask test client route with a keyless config override. |
| Mobile layout | Chrome DevTools device emulation at 390 × 1100 CSS pixels | Passed; `innerWidth`, document width and body width were all 390px. Only the clipped decorative background paths extend outside the viewport. |
| Keyboard access | Chrome Tab sequence on the saved summary at 390px | Passed through navigation links, motion control, brief link and Generate button; focused interactive controls showed a visible outline. |
| Python syntax | `.venv/bin/python -m compileall -q app.py config.py models routes services scripts` | Passed. This checks syntax; no configured static type checker was found. |
| Whitespace | `git diff --check` | Passed after final edits. |

The earlier full suite reported 248 passed before the empty-limitation regression
was added. The final run reported **249 passed in 8.29s**, with no skips. The
focused suite reports **77 passed in 4.17s**. Provider and database failures in
automated tests use controlled stubs; the successful row above is the separate
real-provider/MySQL evidence.

### Persisted provenance

The successful MySQL row stores the fixed request, provider/model, UTC generation
time, input fingerprint, exact transmitted context, source mapping, and prompt,
schema, and context versions. Its source mapping points to Incident Case record 1,
revision 1, with the retained-payload identity. Change framing contains the
fictional `CHG-1051` ticket and associated title; it does not claim local exposure.
The full model output is available in MySQL and is rendered in the screenshots;
no provider key or raw HTTP credential is included in the repository.

### Live output quality review

Compared with the source’s authored explanation and controlled baseline examples:

- The real overview and takeaways organized the incident mechanism and impact in
  concise prose and cited exact transmitted excerpts. Matching text does not prove
  that each interpretation is entailed by its source.
- The incident-only run did not invent guidance or a multi-source scope
  comparison; both sections explained why those comparisons were unavailable.
- The `evidence_gaps` limitation was blank in the first real output. This concrete
  miss led to the stricter validator and prompt change. The initial result remains
  historical and must not be presented as output from v6/v4.
- The controlled manual set also covers relevant and unrelated guidance, missing
  fields, multiple evidence types, scope-limited material, missing-versus-absent
  control language, and a false claim paired with a genuine excerpt. Those cases
  are fixtures, not evidence of live-model accuracy. See
  [A5.2 synthesis review](a5-guidance-synthesis.md).

## Acceptance and remaining checks

| Issue 42 area | Status | Evidence or remaining item |
| --- | --- | --- |
| Existing search and complete investigation flow | Verified | Full Flask-client regression suite, current search capture, and retained-source investigation. |
| Grounded generation and saved-result reuse | Partially verified | One successful live v4/v3 generation and MySQL save; automated tests verify no-call reuse. Current v6/v4 live generation remains unverified after later provider/validation failures. |
| Structured validation and prompt/context design | Verified in tests; partial live evidence | Current validator rejects empty explanations and tests pass. The successful real output predates this stricter contract. |
| MySQL initialization and persistence | Verified | `init-db` preserved the database; a real output row and its provenance were queried and reopened. |
| Safe failure and prior-result preservation | Verified | Controlled provider failure tests and current UI missing-key capture preserve the prior MySQL result. |
| Browser ownership and A4 regression coverage | Verified in tests | Existing run ownership, search, filters, ranking, pagination, CRUD, revisions, continuity and BIND checks passed in the full suite. |
| Screenshot and PDF package | Verified | Four current A5 screenshots and `docs/submission/InfraRisk-Analyzer-A5.pdf`; source HTML is included. |
| Project billing disabled | Not verified | Confirm in Google AI Studio/Cloud Console before another provider request. The key’s presence does not prove billing is disabled. |
| Current prompt/schema on live Gemini | Not verified | A later invalid output and provider-unavailable response were not saved. Recheck when provider availability and project billing are confirmed. |

No production approval, local vulnerability/exposure finding, calibrated confidence,
or guaranteed semantic correctness is claimed. Free-tier Gemini content can be
used by Google to improve products; send only public educational evidence and
fictional/sanitized IT Change metadata. The free tier has model-specific limits,
and availability or quotas can change. See the current
[Gemini pricing and free-tier terms](https://ai.google.dev/gemini-api/docs/pricing),
[Gemini API terms](https://ai.google.dev/gemini-api/terms), and
[Gemini 3.5 Flash-Lite capabilities](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite).

## Rubric evidence map

This map identifies where evidence exists; it does not predict points.

| Rubric | Evidence | Status |
| --- | --- | --- |
| Retrieval workflow · 15 | Stored Incident Case lookup, completed owned investigation, retained context, rendered summary and citations | Verified; real end-to-end run used a public incident and saved record. |
| Intelligent capability · 20 | Four-section Evidence Summary, one successful real output, live gap identified and corrected in current validator/prompt | Partial; v6/v4 still needs a successful live response. |
| Prompt/context design · 15 | Versioned system task, fixed request, bounded allowlisted retained context, included/excluded fields in README and A5.2 notes | Verified in implementation/tests; new prompt not yet live-verified. |
| Structured output/validation · 15 | Versioned JSON contract, exact excerpt/source checks, safe escaping, empty-limit rejection and malformed-output tests | Verified in controlled tests; live output evidence uses earlier v3 schema. |
| Storage · 10 | Additive MySQL table, saved output/provenance row 3, timestamp, request, versions, source record/revision and fingerprint | Verified against actual MySQL. |
| Reliability · 10 | Missing key, quota, timeouts, validation, persistence rollback, ownership and stale-action tests; prior result retained | Verified in tests and missing-key UI. |
| Organization · 5 | Flask route, coordination/context service, provider adapter, contract, model, and template remain separated | Verified by implementation review. |
| Documentation · 10 | README, this release record, A5 PDF, current screenshots, free-tier data-use and limitations | Delivered; billing confirmation and current-contract live run remain student-only checks. |

## Run and next steps

Start MySQL, initialize the schema non-destructively, and run the local app using
the commands in the README. For a fresh setup, configure `DATABASE_URL`, a private
`SECRET_KEY`, and `GEMINI_API_KEY`; keep the Google project’s billing disabled.
Run `.venv/bin/python scripts/a5_live_verify.py --live` only after confirming
project billing and only with public/sanitized data. The script creates a new
browser-owned investigation and one saved summary. It never prints the key.

A6 could compare lessons across multiple retained Incident Cases, suggest
candidate mitigations for Operator review, and collect feedback on usefulness.
Those capabilities are future work; this A5 feature does not approve changes or
make decisions for an Operator.
