# A4 data and retrieval model

```text
IncidentCase 1 ───< InvestigationBrief
IncidentCase 1 ───< SearchTelemetry (optional selected_case_id)
ControlledScenario 1 ───< ChangeRiskReview
ChangeRiskReview 1 ───< EvidenceArtifact
ChangeRiskReview 1 ───< AuditEvent
```

## IncidentCase

`IncidentCase` is a reviewed historical public record, deliberately separate
from an IT Change. It stores `source_organization`, `source_type`, `title`,
`published_date`, `original_url`, `retrieved_at`, `incident_type`,
`technology`, `triggering_change`, `impact`, `cause`, `lesson`, and bounded
`searchable_text`. `reviewed` and `review_status` prevent a pending or rejected
source snapshot from entering normal search. `availability` and `source_error`
make stale or unavailable source conditions explicit.

## ChangeRiskReview and EvidenceArtifact

`ChangeRiskReview` is the existing stored proposed-work record. A search can
include it when a keyword query matches its title or description and no
Incident Case-only filter is selected. It remains an IT Change review, not an
Incident Case. Its optional `EvidenceArtifact` children retain selected,
source-attributed External Intelligence from the earlier workflow.

## InvestigationBrief

`InvestigationBrief` connects one Incident Case to an Operator-authored
conclusion: Risk Finding, uncertainty, preventative control, missing control,
next checks, source attribution, triggering change, impact, and the selected
Change Ticket. It is a reviewable conclusion, not an Approval Record.

## SearchTelemetry

`SearchTelemetry` records `original_query`, `normalized_query`, `filters`,
`sort`, `page`, `result_count`, `no_results`, optional `selected_case_id`,
optional `selected_rank`, `event_type`, and `created_at`. It intentionally
does not store an identity, credentials, or arbitrary page contents. Search
telemetry is best effort: a failed write rolls back its own transaction and
does not discard the search result.

## Retrieval behavior

1. Read accepted, reviewed Incident Cases from the database.
2. Apply keyword and metadata filters; filters combine with AND semantics.
3. Add matching Change-Risk Reviews for an unfiltered keyword search.
4. Rank by transparent relevance or sort by newest, oldest, or title.
5. Paginate at ten records per page and preserve all GET parameters in links.
6. Render source attribution, match reason, result count, and the educational
   boundary that a match is not proof of local exposure.

Relevance favors exact title matches, then title terms, then bounded technology
or incident-type/evidence matches. Change-Risk Review description matches now
receive a bounded repeated-term boost so ties are deterministic without
allowing description text to outrank a title match.
