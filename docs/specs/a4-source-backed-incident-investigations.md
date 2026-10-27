# A4 — Source-Backed Incident Investigations and Search

## Evidence expansion — agreed direction (2026-10-26)

The next improvement focuses on evidence before redesigning supporting workspaces. The Operator accepted these directions during design review; implementation details remain under discussion:

- Provide a complete evidence detail view with source facts, attribution, publication and snapshot dates, and match context.
- Add two verified public Incident Cases and case-specific explanations, findings, controls, and Pawcket guidance.
- Distinguish evidence purpose (Incident Evidence, Industry Guidance, Research) from document format (such as Postmortem or Outage Report). Incident Cases support guided investigations; guidance and research provide supporting context through their own detail views.
- Improve full-record import review and preserve previously reviewed snapshots.
- Retain progress across multiple investigations and allow completed Investigation Briefs to be reopened.
- Include AWS, IBM, Splunk, and Cloudflare in the source catalog with real source material, classified according to its purpose rather than treating every organization as an incident provider.
- Correct the existing network-isolation case to the April 2011 AWS EBS report (https://aws.amazon.com/message/65648/). Add the February 2017 AWS S3 disruption (https://aws.amazon.com/message/41926/) and June 2022 Cloudflare outage (https://blog.cloudflare.com/cloudflare-outage-on-june-21-2022/) as distinct Incident Cases.
- Acceptance means attribution and summary were checked for educational use; applicability to an IT Change requires separate assessment.
- Keep the accepted snapshot searchable while a replacement awaits review. Existing briefs retain the exact evidence snapshot used. Pending and rejected records cannot enter the normal investigation flow.
- Save multiple investigations for the same browser across application restarts, with individual resume links and completed briefs. Accounts and cross-device access are deferred.
- Start with curated snapshots from all four organizations, reviewed before publication. Search reads stored evidence; source updates enter a separate review queue.
- Allow Operators to attach relevant Industry Guidance alongside incident evidence. Investigation Briefs distinguish incident facts, recommended practices, and remaining uncertainty; Pawcket explains each source's contribution.
- Show the reviewed library before a query is entered, with source and evidence-purpose filters, a featured investigation, and resume links. Results open evidence details; Incident Cases also offer Start investigation.
- The Operator confirmed the consolidated scope and authorized autonomous implementation on 2026-10-26.

## Problem Statement

InfraRisk Analyzer currently stores Change-Risk Reviews and selected External Intelligence, but its retrieval experience is still centered on displaying records or performing narrowly scoped vulnerability lookups. An Operator needs a more meaningful way to find, understand, and apply operational intelligence.

The A4 experience should not become a generic search page. It should help a junior IT Operator investigate real-world infrastructure failures, understand the technical cause, and connect the lesson to a proposed IT Change. The product must remain source-attributed and educational: a search match is not proof of local exposure, and the application does not approve production changes.

## Solution

Extend InfraRisk Analyzer into a source-backed infrastructure investigation console. Store reviewed Incident Cases adapted from public infrastructure incident reports, outage reports, postmortems, research, and reliability guidance. Search the stored Incident Cases and existing Change Reviews using keyword search, Boolean filters, relevance-oriented ranking, sorting, pagination, and search telemetry.

The featured vertical slice uses the April 2011 AWS EBS network-change Incident Case, alongside the February 2017 AWS S3 disruption and June 2022 Cloudflare outage. IBM and Splunk documentation provide supporting Industry Guidance. The Operator reads the case briefing, searches stored evidence, inspects an Evidence Lead, asks Pawcket for a plain-language explanation, connects the lesson to a Risk Finding, identifies a preventative control, and produces an Investigation Brief.

The interface uses the validated mission-control direction: one active investigation step at a time, a compact progress rail, progressive evidence reveal, an illustrated interactive vector cat named Pawcket, and a conclusion that replaces the working panel instead of stacking below it. Pawcket offers dismissible step-specific hints and purposeful reactions. Search presents common filters first and groups remaining filters under “More filters.” The shared UI retains its navy, teal, and amber palette, adapts to mobile, and supports keyboard use and reduced motion.

## Confirmed shared presentation · October 26, 2026

Investigation search, Evidence Lead details, and the active investigation adopt the Change Review Board's navy panels, teal emphasis, and decorative moving packet paths. Search results and source-detail cards support reversible card focus with explicit keyboard controls. The active investigation retains one task at a time, its progress rail, and Pawcket. Motion can be paused and respects reduced-motion preferences; the background does not imply live acquisition or telemetry. Saved Reviews and Guided BIND Remediation share this presentation.

## User Stories

1. As an Operator, I want to start an investigation, so that I have a clear purpose for using the application.
2. As an Operator, I want to open an Incident Case, so that I can study a real-world infrastructure failure.
3. As an Operator, I want to see the triggering change, so that I understand what action preceded the incident.
4. As an Operator, I want to see the affected technology, so that I can orient myself before searching.
5. As an Operator, I want to see the operational impact, so that the technical failure has meaningful consequences.
6. As an Operator, I want to see the source organization, publication date, and original URL, so that I can verify the case.
7. As an Operator, I want to search stored Incident Cases with a keyword or phrase, so that I can find relevant operational evidence.
8. As an Operator, I want the search query preserved in the URL, so that I can share or revisit an investigation.
9. As an Operator, I want the search field to preserve my original query, so that I understand what produced the result set.
10. As an Operator, I want searches to normalize whitespace and case, so that minor input differences do not change expected matches.
11. As an Operator, I want empty or whitespace-only searches handled clearly, so that the application does not show a confusing blank state.
12. As an Operator, I want to search across Incident Case titles and searchable evidence text, so that I can find cases using the terms I know.
13. As an Operator, I want to search existing Change Reviews, so that real incident lessons can be connected to proposed work.
14. As an Operator, I want to filter by source organization, so that I can narrow results to AWS, Cloudflare, IBM, Splunk, or another supported source.
15. As an Operator, I want to filter by incident type or change type, so that I can focus on network, DNS, deployment, access, configuration, or capacity failures.
16. As an Operator, I want to filter by technology, so that I can find cases involving systems relevant to the current Change-Risk Review.
17. As an Operator, I want multiple filters to work together, so that I can narrow a broad search to a useful investigation set.
18. As an Operator, I want to remove or change filters without editing source code, so that I can explore different retrieval questions.
19. As an Operator, I want to sort by relevance, newest, oldest, and title, so that I can inspect results according to my current purpose.
20. As an Operator, I want relevance ranking to favor exact title matches, title matches, technology matches, and evidence-text matches, so that the strongest leads appear first.
21. As an Operator, I want to see why an Evidence Lead matched, so that I do not mistake a keyword coincidence for causation.
22. As an Operator, I want results paginated, so that the interface remains scannable and does not load every record at once.
23. As an Operator, I want pagination links to preserve my query, filters, and sort order, so that navigation does not reset my investigation.
24. As an Operator, I want a clear result count and page range, so that I understand the size of the retrieved set.
25. As an Operator, I want a useful empty state, so that I know whether to broaden the search, remove a filter, or browse all cases.
26. As an Operator, I want each result to identify its Incident Case or Change Review, so that I know what the evidence belongs to.
27. As an Operator, I want to inspect an Evidence Lead before connecting it to a finding, so that I can review the source facts first.
28. As an Operator, I want to see the original source evidence and attribution, so that the application does not hide where the claim came from.
29. As an Operator, I want to distinguish Incident Evidence, Industry Guidance, and Research, so that I understand the strength and purpose of a source.
30. As an Operator, I want Pawcket to explain technical evidence in plain language, so that I can learn without losing the technical source facts.
31. As an Operator, I want Pawcket's explanation beside the technical evidence, so that I do not have to leave the investigation to understand a term.
32. As an Operator, I want Pawcket to use grumpy, backhanded humor, so that the investigation feels memorable rather than sterile.
33. As an Operator, I want humor to target weak reasoning, suspicious infrastructure, or the situation—not my identity or intelligence—so that the learning experience remains respectful.
34. As an Operator, I want Pawcket to be blunt when I overclaim from weak evidence, so that I learn the difference between a lead and a finding.
35. As an Operator, I want the application to block an unsupported connection between a weak product match and a Risk Finding, so that the workflow does not reward incorrect reasoning.
36. As an Operator, I want to connect a credible Evidence Lead to a Risk Finding, so that I can state what the evidence supports.
37. As an Operator, I want to record what remains unknown, so that uncertainty is visible in the final conclusion.
38. As an Operator, I want to identify a preventative control, so that the investigation produces an operational lesson rather than only a description of failure.
39. As an Operator, I want the workflow to distinguish a real incident lesson from proof that my current system is affected, so that I do not overstate the evidence.
40. As an Operator, I want to create an Investigation Brief, so that I have a concise reviewable output.
41. As an Operator, I want the Investigation Brief to include the source, triggering change, impact, Risk Finding, uncertainty, missing control, and next checks, so that another reviewer can understand my reasoning.
42. As an Operator, I want the Investigation Brief to retain links to the original source, so that the conclusion remains auditable.
43. As an Operator, I want a progress rail, so that I know whether I am discovering, assessing, or concluding.
44. As an Operator, I want only one active task at a time, so that the interface does not overwhelm me with every possible detail.
45. As an Operator, I want completed evidence to collapse or be summarized, so that the investigation remains readable as it grows.
46. As an Operator, I want to record that I inspected a result, connected a finding, and created a brief, so that search activity can support later evaluation.
47. As an Operator, I want search telemetry to record the normalized query, filters, sort option, result count, page, timestamp, and no-result state, so that retrieval quality can be evaluated.
48. As an Operator, I want telemetry failures not to prevent the investigation from continuing, so that a secondary logging problem does not destroy the primary workflow.
49. As an Operator, I want imported source records reviewed before they become searchable, so that malformed or irrelevant scraped content does not become intelligence.
50. As an Operator, I want source snapshots to retain retrieval time and original URL, so that historical cases remain explainable when external pages change.
51. As an Operator, I want unavailable or stale sources labeled clearly, so that the application does not imply freshness it cannot guarantee.
52. As an Operator, I want the first case to use a real public AWS incident report, so that the workflow feels industry-related rather than invented.
53. As an Operator, I want future cases from Cloudflare, IBM, Splunk, and other curated sources to fit the same model, so that the application can grow without changing the investigation concept.
54. As an Operator, I want the existing Change Review Board and BIND Remediation Lab to remain available, so that A4 extends rather than erases prior coursework.
55. As an Operator, I want the application to distinguish public Incident Cases from proposed IT Changes, so that historical events are not presented as live production records.
56. As an Operator, I want the application to distinguish an Investigation Brief from an approval decision, so that I do not mistake the educational tool for production change authority.
57. As an Operator, I want understandable messages for invalid filters, invalid pages, database failures, source import failures, and malformed records, so that operational problems do not expose tracebacks.
58. As an Operator, I want a small evaluation set of representative queries, so that the project can discuss precision, recall, false positives, missed cases, and ranking quality.
59. As an Operator, I want to interact with an illustrated Pawcket to reveal or dismiss a step-specific hint, so that character guidance stays available without taking over the investigation.
60. As an Operator, I want Pawcket's expression to reflect investigation progress and mistakes, so that the guide feels responsive while keeping its technical claims grounded.
61. As an Operator, I want to resume my current investigation or start a new one from the featured case, so that I can continue or reset the guided workflow intentionally.
62. As an Operator, I want the active investigation step, Pawcket, and progress rail to adapt to a phone layout, so that evidence remains readable on a small screen.
63. As an Operator, I want the investigation controls to support keyboard navigation, visible focus, and reduced motion, so that I can use the workflow with different access needs.

## Implementation Decisions

- The application remains a Flask and Flask-SQLAlchemy application using MySQL outside tests and existing persistent CRUD behavior.
- The primary application seam is an application-level `IncidentInvestigationService` exercised through Flask route tests. It coordinates stored retrieval, source import review, investigation state, Pawcket explanations, telemetry, and Investigation Brief creation.
- Source acquisition is separated from stored retrieval. The initial catalog contains reviewed curated summaries from AWS, Cloudflare, IBM, and Splunk; staging a catalog record does not perform live acquisition or reset its source-verification date.
- Normal user searches operate on stored records. Searches do not call external websites synchronously.
- Source adapters retrieve only explicitly curated public incident, postmortem, research, or reliability pages. The application does not crawl an entire domain.
- Imported records enter a reviewable import state before becoming searchable. The reviewed record stores source organization, source type, title, published date when available, original URL, retrieval timestamp, triggering change, affected technology, impact, cause, lesson, and bounded searchable text.
- A source record is classified as Incident Evidence, Industry Guidance, or Research. The classification is visible in search results and detail views.
- Incident Cases are distinct from existing IT Changes. An Incident Case represents a historical public event; an IT Change represents proposed work.
- Search supports GET query parameters, preserves the original query for display, trims unnecessary whitespace, applies consistent case handling, and rejects or explains empty input.
- Search spans at least two meaningful stored fields, including title and normalized searchable evidence text. Metadata such as source type, source organization, incident type, and technology is used for filters and ranking context rather than being silently treated as prose.
- Boolean filters combine with the keyword query using AND semantics. At minimum, source organization and incident/change type are supported filters; technology is an additional recommended filter.
- Sorting supports relevance, newest, oldest, and title order. Relevance uses a transparent rule-based score: exact title match outranks partial title match, title matches outrank evidence-text-only matches, and technology/change-type matches contribute bounded boosts. The reason for a match is rendered to the Operator.
- Retrieval order is retrieve, filter, rank or sort, paginate, then render. The database query must not load the full result set into the template for normal search pages.
- Pagination defaults to a bounded page size between ten and twenty records and preserves query, filters, and sort parameters in navigation links.
- Search telemetry records query, normalized query, timestamp, filters, sort option, page, result count, no-result state, and optional selected result/rank. It does not store unnecessary personal information.
- Telemetry is best-effort. A telemetry write failure rolls back its own transaction where appropriate, reports a non-blocking message, and does not prevent the primary search or investigation result from rendering.
- The AWS vertical slice uses the validated state flow from the prototype: briefing → evidence discovery → Evidence Lead inspection → plain-language explanation → Risk Finding → preventative control → Investigation Brief. A weak lead cannot advance to a Risk Finding; a thin evidence path can end with insufficient evidence rather than forcing a conclusion.
- Pawcket is deterministic in the first implementation. Its messages are selected from structured investigation states and explain technical concepts without making an approval decision.
- Pawcket is rendered as a purpose-drawn vector character with a small set of expression/pose variants. The Operator can open or dismiss a step-specific hint by interacting with Pawcket; the character reacts to investigation progress and errors. Keyboard controls and reduced-motion preferences are supported.
- Pawcket's humor may be blunt and backhanded about weak reasoning, suspicious infrastructure, or the situation. It must not attack the Operator's identity, intelligence, or lack of prior knowledge.
- The UI uses the validated mission-control interaction direction: one active step, compact progress rail, progressive evidence reveal, source-backed detail, and a conclusion that replaces the working panel rather than stacking every prior step.
- The shared interface retains the established navy, teal, and amber palette and uses consistent navigation, type scale, spacing, buttons, form fields, cards, and notices. The A4 desktop layout places progress, active task/evidence, and Pawcket in distinct areas; mobile stacks them with the active task first.
- The Investigations entry point opens stored-case search. “Start an Investigation” opens the featured AWS case briefing, and an Operator can resume the current investigation or start a new one.
- Multiple investigations resume in the same browser through database-backed progress identified by a persistent Flask session cookie with the framework's default 31-day lifetime. Starting a new investigation preserves other runs and completed briefs. Forms carry an explicit run identifier, and completed briefs retain exact primary and supporting source snapshots.
- The Investigation Brief contains the investigated Incident Case or IT Change, source evidence, triggering change, impact or potential impact, Risk Finding, remaining uncertainty, missing preventative control, recommended next checks, and source links.
- The existing NVD/CISA External Intelligence workflow and Guided BIND Remediation Lab remain available. This A4 feature does not reinterpret an NVD match as local exposure and does not replace the BIND lab with general incident cases.
- The application continues to state that it is demonstration and educational software, not a production change-management authority, live vulnerability scanner, or exhaustive incident database.

The prototype established the decision-rich state shape. The important transition rules are:

```text
briefing → evidence discovery → lead inspection → explanation → finding → control → brief-ready
weak lead ───────────────────────────────────────────────X→ finding
thin evidence → explanation → insufficient evidence
```

## Testing Decisions

- Test observable application behavior through the highest available Flask route/application seam rather than asserting template structure or private helper implementation.
- Use the existing Flask test client, testing configuration, SQLite database, mocked external services, and existing NVD/CISA route-test patterns as prior art.
- Add a fake source adapter or fixture provider so the AWS Incident Case can be imported and searched deterministically without network access.
- Test successful source import review, persistence, source attribution, retrieval timestamp, and availability/staleness states.
- Test query normalization, empty queries, multi-field matching, source/type/technology filters, combined Boolean filtering, invalid filter values, invalid page numbers, and very long queries.
- Test relevance ranking with exact title matches, partial title matches, technology matches, and evidence-text-only matches.
- Test newest, oldest, and title sorting and verify that sorting and pagination preserve all search parameters.
- Test result counts, page ranges, no-result guidance, and source-type distinctions in the rendered application response.
- Test the AWS investigation happy path from case briefing through Investigation Brief.
- Test that a weak product match cannot become a Risk Finding and that Pawcket explains why the match is insufficient.
- Test that a thin evidence path can end in an insufficient-evidence conclusion without claiming safety or local exposure.
- Test Pawcket's deterministic messages at the relevant state transitions, including plain-language explanation and respectful blunt correction.
- Test that Investigation Brief creation includes source links, uncertainty, missing controls, and recommended next checks.
- Test telemetry fields, selected-result/rank recording, no-result events, and non-blocking telemetry failure behavior.
- Test database transaction rollback for failed search telemetry or persistence operations without losing the prior review data.
- Test source acquisition failures, malformed source content, unavailable pages, missing fields, duplicate source records, and preserved stored snapshots.
- Test that existing Change Review Board, NVD/CISA External Intelligence, Saved Reviews, and BIND Remediation behavior remains intact.
- Evaluate at least five representative queries across Incident Cases and Change Reviews. For each, record expected relevant records, actual results, top-result usefulness, false positives, missed records, precision observations, recall observations, and one ranking improvement.
- Avoid testing CSS layout, animation timing, or prototype DOM structure as production behavior. The prototype is a primary design reference; production tests should verify the user-visible workflow and data contracts.

## Out of Scope

- A crawler that scans arbitrary websites or entire domains.
- Continuous background scraping, scheduling, or a production-grade content ingestion platform.
- Automatic publication of scraped records without import review.
- Calling external websites during every user search.
- Semantic embeddings, vector search, personalized ranking, autocomplete, recommendations, or retrieval-augmented generation.
- Treating a public Incident Case as proof that the selected local Affected System is exposed or vulnerable.
- Production change approval, automatic blocking, unattended remediation, or arbitrary generated commands.
- Replacing NVD/CISA acquisition or the Guided BIND Remediation Lab.
- Real-time incident feeds, private company postmortems, or access to internal operational systems.
- A large source catalog beyond the first AWS vertical slice and bounded future adapters.
- User authentication, multi-user permissions, or personalized telemetry.
- A full incident-management system with responders, escalation, paging, or service-health monitoring.

## Further Notes

- The first demonstration should be easy to explain: an Operator investigates an AWS network-change outage, understands the failure in simple language, identifies a preventative control, and produces an Investigation Brief.
- Public source attribution, retrieval timestamps, source type, and uncertainty should remain visible enough that the application teaches evidence discipline rather than presenting polished but unsupported conclusions.
- The A4 tagline may evolve from the Assignment 1 homepage wording toward “Investigate real outages. Prepare safer infrastructure changes.” while retaining the existing disclosure that the application is educational and not an approval authority.
- The mission-control interface and Pawcket personality were validated through the throwaway investigation prototypes. The prototype remains a primary design reference; production UI should absorb its state and information-hierarchy decisions without copying its untested HTML shell.
