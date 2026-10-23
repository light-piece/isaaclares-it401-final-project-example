# A4 retrieval evaluation

This evaluation measures the stored retrieval seam used by `/investigations/search`.
It is a deterministic evaluation of the checked-in demonstration records, not a
claim about production incident coverage or live source freshness.

## Evaluation setup

The fixture contains the accepted AWS Incident Case and representative stored
Change-Risk Reviews derived from the six demonstration IT Changes. A normal
search reads these records from the database; it does not call AWS or another
external source. Re-run the route tests with:

```bash
.venv/bin/pytest -q tests/test_incident_investigations.py
```

The search contract is: normalize whitespace and case, apply filters with AND
semantics, rank, paginate at ten records per page, render a match explanation,
then write best-effort Search Telemetry.

## Query results

| Query and filters | Expected relevant records | Actual result set in the evaluation fixture | Top-result usefulness | False positives | Missed records | Precision / recall observation | Ranking observation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `network traffic` · relevance | AWS network traffic shift Incident Case | AWS network traffic shift isolated storage nodes | Useful: title and technology match | None | None | 1/1 precision; 1/1 recall for the expected set | Title match is correctly above evidence-text matches |
| `DNS cutover` · relevance | DNS Cutover for Student Portal Change-Risk Review | DNS Cutover for Student Portal | Useful: exact title match | None | None | 1/1 precision; 1/1 recall | Exact title match receives the strongest score |
| `registration service` · relevance | Web App Deployment for Registration Service Change-Risk Review | Web App Deployment for Registration Service | Useful: title match | None | None | 1/1 precision; 1/1 recall | Title match beats a description-only match |
| `rollback` · relevance | AWS Incident Case plus reviews whose stored description documents rollback | AWS Incident Case followed by matching Change-Risk Reviews | Useful, but broad: rollback is common across the fixture | Other reviews with a rollback plan are plausible leads, not false positives | None in the fixture | Precision is lower because the term is broad; recall is complete for records containing the term | Repeated description evidence now breaks ties deterministically while preserving title precedence |
| `quantum storage` · relevance | No record | No reviewed Incident Case or Change-Risk Review matched | Useful empty state: recommends broadening the search | None | None | 0/0 relevant retrieved; no claim of safety | No ranking claim is made for an empty set |

“Relevant” is defined before running the query from the fixture’s record
content, not inferred from the result order. A keyword match is an Evidence
Lead: it does not establish that the selected Affected System has the same
condition.

## Findings and improvement

The first four queries show that exact and partial title matches are easy to
interpret, while broad operational terms such as `rollback` produce a larger
candidate set that still needs Operator inspection. The initial ranking logic
gave every Change-Risk Review with a description match the same score, so equal
matches fell back to title order. The ranking now adds a bounded score for
repeated description evidence, capped at three occurrences per term. Title
matches still outrank description-only matches. The regression is covered by
`test_search_ranks_repeated_change_risk_review_description_matches_deterministically`.

The main remaining recall limitation is dataset breadth: this release ships
one accepted Incident Case and a small demonstration set. Additional curated
Cloudflare, IBM, Splunk, or other source adapters are future work, not hidden
coverage in this evaluation.

## Telemetry observations

Each successful search records the original and normalized query, filters,
sort, page, result count, no-result state, and timestamp in `SearchTelemetry`.
Investigation activity records selected case and rank through the same
best-effort seam. If the telemetry write fails, the result page remains
available and displays a non-blocking message; the search transaction is not
treated as an approval or production action.

## Evidence index

The checked-in browser evidence is listed in the README. It covers the search
form, result with source/type and match reason, combined filters and sorting,
preserved pagination state, no-results guidance, telemetry-backed result
message, source attribution, and the mission-control investigation with
Pawcket. Route tests additionally cover source-import failure handling and the
completed Investigation Brief.
