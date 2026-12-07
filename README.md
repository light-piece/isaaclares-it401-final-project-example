# InfraRisk Analyzer — A6 Decision Support

**Student:** Isaac Lares · **Course:** IT 401 · **Assignment:** A6 decision support

**Development branch:** `isaaclares-it401-a6`. The A5 workflow, live-generation and
MySQL evidence remain recorded in the
[release verification](docs/a5-release-verification.md) and
[submission PDF](docs/submission/InfraRisk-Analyzer-A5.pdf).

## A6 Decision Support

**Development branch:** `isaaclares-it401-a6` (branched from the A5 project commit).
The existing A5 Gemini Evidence Summary remains the intelligent feature. A6 adds a
human decision-support layer to its saved-summary page; it does not replace the
summary or change a manually assigned Risk Level, Review Status, or production
approval boundary. The complete A6 evidence document is
[InfraRisk Analyzer A6 submission](docs/submission/InfraRisk-Analyzer-A6.pdf).
Rebuild the PDF and vector interface previews with
`.venv/bin/python scripts/create_a6_submission.py`.

### Decision Support

**Decision problem:** After reviewing a source-backed Incident Case and completing
an Investigation Brief, an Operator needs to choose a useful next review step while
recognizing that historical evidence may not describe the local Affected System.

**Target user:** The existing InfraRisk Analyzer Operator: a junior sysadmin,
network-ops practitioner, or DevOps learner preparing or reviewing an IT Change.

**Generated recommendation:** The interface presents the completed Brief's
`next_checks` as the primary Next Review Step. The Brief's remaining uncertainty
and missing-control question become alternatives when present. This ranking is
deterministic and comes from the existing Brief; Gemini is not asked to generate a
second recommendation. The current A5 summary supplies retained citations and
source excerpts that explain the incident context behind the review choices.

**Explanation and evidence:** Each option names its Brief field and the A5 summary
concepts used to find matching claims. Its evidence disclosure shows each excerpt,
source handle, source title, and field, marking context-only excerpts when no
concept-specific claim is available. Citations support historical evidence; they
do not prove local exposure. The ranking rule and evidence limitation are visible.

**Alternatives and comparison:** The primary step is compared with the Brief's
uncertainty and missing-control questions. Each card shows its Brief basis,
Evidence Support, and confidence explanation. Alternatives are omitted when the
Brief lacks the corresponding content; a missing next check or fewer than two usable steps produces a
clear no-comparison state.

### Decision Workflow Diagram

```text
Operator request and completed Investigation Brief
                         ↓
Retrieve retained Incident Case, guidance, and research
                         ↓
Generate and save the A5 Evidence Summary with citations
                         ↓
Check the saved summary matches current effective inputs
                         ↓
Explain Brief-based Next Review Steps and compare alternatives
                         ↓
Operator accepts, rejects, or selects an alternative
                         ↓
Persist the shown options, confidence, decision, rating, comment, and UTC time
```

### Explainability

**Evidence:** The decision-support layer displays source-attributed excerpts from
the current A5 Evidence Summary and keeps the original source references available.
An excerpt is retained curated evidence, not a publisher quotation; citation
matching alone does not prove that a claim follows from a source.

**Reasoning:** The primary option is the Brief's authored next check. Remaining
uncertainty and missing-control questions are the alternatives. Each option states
the Brief field it came from. The application does not infer that a missing
documented control is absent in the local environment.

**Recommendation strategy:** `services/decision_support.py` builds the comparison
deterministically from the completed Brief and current A5 summary. A historical
summary, absent usable citations, a missing next check, or fewer than two Brief questions yields no
current recommendation comparison. Decision support remains separate from A5
retrieval and generation.

### Confidence

The label is **Evidence Support**, not a probability that the action is correct or
that a local system is affected. It is computed per option from claims matching
that option's A5 evidence concepts. High requires citations from at least two
retained sources and no stated limitation in the matching sections. Medium
indicates a matching claim with one source or a relevant limitation. Low means
only overview context is available, with no concept-specific claim. No usable
citations means no comparison is shown. A5 always says local applicability is
unknown; this caveat remains visible at every level and does not reduce support for
the historical source pattern. A5's structural citation checks do not verify
entailment or source completeness; Operators must inspect excerpts and limitations.

### User Feedback

The Operator can accept the primary step, reject the recommendation, or select an
alternative; each submission requires a usefulness rating from 1 to 5 and accepts
an optional comment. MySQL stores the decision, selected option, displayed
confidence, timestamp, usefulness rating, comment, summary and Brief identifiers,
and a snapshot of the options and evidence shown. The page shows recent records for
that summary. This telemetry could help evaluate which review questions Operators
find useful and where explanations need work. Ratings are subjective and do not
prove that a selected step was completed or improved an outcome.

The additive `decision_support_records` table is created by the existing schema
command: `.venv/bin/flask --app app init-db` against the configured MySQL database.
Run `.venv/bin/python scripts/a6_mysql_smoke.py` to exercise a disposable feedback
submission against MySQL; it removes the fixture rows when it completes.
On November 30, 2026, the student ran this check locally and reported that the
alternative, confidence snapshot, rating, comment, and UTC timestamp persisted;
the script reported that it removed its disposable rows.

### Evaluation

The workflow makes the existing evidence easier to act on by separating a primary
step from alternatives, showing the Brief basis and cited evidence, and requiring
the Operator to record a response and usefulness rating. The comparison uses
meaningful criteria: the Brief question each option addresses and the Evidence
Support level. Limitations include dependence on the quality of the Brief and A5
citations, a small deterministic set of options, and no observed outcome telemetry
that confirms whether an action was performed. User ratings and comments are
feedback, not an accuracy benchmark.

### Screenshots

The PDF includes representative vector interface previews of the recommendation,
alternatives, confidence, source evidence, and feedback controls. The following
Chrome captures show the running local demo with educational demonstration data
and a pre-seeded summary; they are not evidence of a live Gemini request.

![Running A6 recommendation and comparison](docs/screenshots/a6-live-workflow.png)

![Running A6 feedback controls](docs/screenshots/a6-live-feedback.png)

On December 2, 2026, `.venv/bin/pytest -q -p no:cacheprovider` passed
all 250 tests. The following vector previews are illustrative.

![A6 Evidence Summary recommendation and evidence-support label](docs/screenshots/a6-decision-support-desktop.svg)

![A6 alternatives, comparison criteria, and confidence explanations](docs/screenshots/a6-decision-support-comparison.svg)

![A6 accept, alternative selection, reject, rating, and comment controls](docs/screenshots/a6-decision-support-feedback.svg)

### Reliability

- No saved A5 summary: prompt the Operator to generate one before showing Decision
  Support.
- Historical or stale summary: keep it readable but suppress current options.
- Missing citations or too few Brief questions: explain why a comparison is
  unavailable.
- Low Evidence Support: show its label and reason beside the step.
- Missing feedback: require a 1–5 usefulness rating; comment remains optional.
- Database failure while saving: roll back the request and show the existing
  database-unavailable response; do not display feedback as saved.
- Gemini unavailable: existing A5 error behavior remains; no fake output or
  recommendation is created.

### Future Work

Evaluate the options with Operators using blinded usefulness studies, record
follow-up outcomes only when verified by the Operator, improve the mapping from
Brief questions to cited evidence, and broaden candidate steps only when each has a
clear source and review boundary. Any future confidence calibration should use
observed outcomes and remain distinct from local risk probability.

## Current local MySQL setup

The expired Aiven trial has been replaced on this workstation by **MySQL 8.4 in
Docker**, listening only on `127.0.0.1:3307`. The application still uses Flask,
SQLAlchemy and persistent MySQL. The local application is
served at **http://127.0.0.1:5050/investigations/search**; port 5050 avoids the
macOS service already using port 5000.

**Hosting change and assignment objective:** Earlier A3 verification used the
instructor-approved Aiven MySQL fallback after CI-Keys SSH access was unavailable.
After the Aiven trial expired, the application and database moved to this Mac for
local development and demonstration. The current setup does not depend on the
expired hosted database. Earlier A3/A4 reports describe their original environment;
the local verification linked below documents the replacement.

The professor's stated persistence objective is to store, manage and retrieve
information using MySQL and SQLAlchemy, with information surviving beyond one
execution and supporting later search, retrieval and intelligent analysis. The
local setup preserves that behavior: SQLAlchemy reads and writes a real MySQL
database, and the Docker volume retains saved records across Flask restarts and
MySQL container restarts. Reviews, retained evidence, investigations, search
activity and successfully generated summaries use persistent database tables.
They are not recreated in memory every time the app starts. The MySQL CRUD check
below verifies that a separate application instance can retrieve and update a
previously saved review. Local hosting changes where these components run while
retaining the database engine and persistence workflow. The site is accessible on
this Mac; a public website URL is not provided by this setup.

This is a reconstructed educational dataset, not an export of the unavailable
Aiven database: **12 explicitly fictional review fixtures**, **5 bundled
source-attributed historical evidence records**, and the registered controlled
BIND scenario. No prior browser investigations, Operator conclusions or AI outputs
are invented. Starting a new investigation creates its own browser-owned records.
The six original sample IT Changes continue to load from the repository's JSON.

On this already provisioned workstation, restart with:

```bash
docker start infrarisk-mysql
.venv/bin/flask --app app init-db
.venv/bin/flask --app app seed-demo-data
FLASK_ENV=production .venv/bin/flask --app app run --host 127.0.0.1 --port 5050 --no-reload --no-debugger
```

Docker must be running first. The named volume `infrarisk-mysql-data` retains rows
when the container is stopped or restarted. Do not remove that volume to restart.
The ignored `.env` points to local MySQL. Generated local credentials are in the
ignored `instance/local-mysql.env`; `instance/local-app.env` records the local
connection and `instance/aiven-connection.env` retains the previous connection
settings only, not an old-data backup. These private files are not included in a
fresh clone. Existing Gemini/NVD settings were preserved when changing the database.
Stop MySQL with `docker stop infrarisk-mysql` when finished.

`seed-demo-data` is safe to repeat: it adds missing fixed-ID demonstration reviews
and bundled sources, preserves existing review edits and source-review decisions,
and refuses conflicting demonstration identities. It creates no AI summaries and
performs no external-source or model calls. Fresh installations can use any MySQL
server through `DATABASE_URL`, then run `init-db` and `seed-demo-data`.

Re-run real MySQL checks without overwriting historical A4 submission evidence:

```bash
.venv/bin/python scripts/a3_mysql_smoke.py
.venv/bin/python scripts/a4_verify.py --output instance/local-mysql-verification.json
.venv/bin/python -m pytest -q
```

The CRUD smoke check removes only the disposable review it creates. The A4 check
records seven judged retrieval queries plus eight reliability/pagination/telemetry
checks, with its own timestamp and current MySQL counts. The local reconstruction
passed those MySQL checks; the captured results are in
[local MySQL verification](docs/a5-local-mysql-verification.json). The new
seed-command regression also checks repeat
execution, preservation of edited records and search/pagination after reopening
the database from a separate app instance.

| Professor's requirement | Current local status |
| --- | --- |
| Continue Flask, SQLAlchemy and MySQL | Running against persistent local MySQL; 12 application tables initialized |
| Existing CRUD | Real MySQL create/read/update/delete smoke check passed across app instances |
| Stored retrieval, ranking, filters and pagination | Reconstructed corpus and real MySQL verification passed |
| Grounded summarization, prompts and structured validation | Implemented and covered by controlled-provider tests |
| Generated output plus provenance storage | Tables initialized; automated summary tests cover atomic storage, reuse and failures |
| Missing-key and other reliability cases | Covered by automated checks; the current UI error path preserves the earlier MySQL result |
| Genuine generated example and MySQL output/provenance proof | One real Gemini structured result is saved as MySQL row 3 with request, source/revision, model, UTC time, and prompt/schema/context versions; later prompt/schema hardening is not yet live-verified |
| A5 screenshots and submission PDF | Current search, saved-summary, validated-output, and missing-key failure captures are included below and in the A5 PDF |
| Provider project billing | The API key and real call were verified; project billing status cannot be inspected from this workspace and must be confirmed in Google AI Studio/Cloud Console |

To exercise A5 manually, search `network traffic`, open the AWS Incident Case,
start an investigation, work through its evidence steps, associate a sample IT
Change, and open **Evidence Summary** from the completed brief. This workstation
has an ignored local `GEMINI_API_KEY`; fresh installations must configure one and
restart the app. Confirm the project has billing disabled before a real call.
Without a key the application shows the unavailable message and saves no fake AI output.
After a real success, Generate reuses the saved result and Regenerate deliberately
requests a new immutable version. Check the timestamp, retained references and
expandable validated JSON for the assignment evidence.

### Captured A5 evidence

These browser captures come from current Flask/Jinja responses and the MySQL-backed
investigation. The saved result is labeled historical in the current UI because the
prompt/schema contract was hardened after that successful live generation. The
current contract rejects missing evidence-gap explanations; a subsequent provider
attempt did not save a result.

![Search page with the AWS Incident Case selected](docs/screenshots/a5-final-search.png)

![Saved real Gemini Evidence Summary with retained citations](docs/screenshots/a5-final-generated.png)

![Persisted structured JSON from the initial live generation](docs/screenshots/a5-final-structured.png)

![Missing-key message with the previous saved summary preserved](docs/screenshots/a5-final-error.png)

![Evidence Summary on a true 390-pixel mobile viewport](docs/screenshots/a5-final-mobile.png)

The [release record](docs/a5-release-verification.md) lists exact commands and
results, rubric evidence, the live-generation quality review, and remaining
account-side checks. The A5 PDF contains these screenshots with concise captions.

## Generate or regenerate an Evidence Summary (A5.3)

Complete an investigation and associate an IT Change as usual. Beside the completed
Investigation Brief, open **Evidence Summary · Generate or reopen**, then explicitly
select **Generate Evidence Summary**. The saved page shows four sections, exact
retained excerpts, source references, UTC timestamp and expandable validated JSON.
Opening that page again reads storage without calling Gemini, even without a key.
The same browser session must own the run; cookie loss loses access. Configure a
private `SECRET_KEY` for deployment. This browser continuity is not authenticated identity.

```text
Owned completed run + matching stored brief
  → exact retained primary incident + attached guidance/research + saved IT Change metadata
  → deterministic allowlist and field/source/total bounds
  → versioned system task + fixed user request + separate context JSON + schema
  → one bounded Gemini structured-output call
  → strict shape/status/length and exact field/excerpt validation
  → recheck ownership and input digest → atomic output + provenance save
  → escaped saved summary + server-owned source references
```

Summarization was selected over arbitrary question answering and classification
because it fits retained evidence without assigning a Risk Level. One primary
Incident Case remains the anchor; attached Industry Guidance and Research are
transmitted as distinct source types. Guidance synthesis explains relationships,
scope differences and gaps beyond the separate authored explanations. Unrelated,
contradictory or sparse evidence must yield bounded explanations or explicit
limitations. No guidance means comparison sections remain `insufficient_evidence`.
Guidance and duplicate reports cannot establish additional incidents or failure
frequency. Missing documentation does not establish an absent control. No source
fetching, generated Mitigations, local applicability claims, original brief changes
or production decisions are authorized.

Configuration: use a dedicated Google AI Studio project **without billing enabled**,
create its API key, and configure `GEMINI_API_KEY`. `GEMINI_MODEL` defaults to
`gemini-3.5-flash-lite`. No other provider, paid fallback, automatic retry or web
grounding is configured. A coding/chat subscription does not pay runtime API costs.
The application cannot inspect billing status; keeping billing disabled is a setup
requirement. Send only public educational records and fictional/sanitized saved
change metadata. Never put credentials, personal information or private production
details into those records. Free-tier content may be used to improve Google products.

Provider documentation checked 2026-11-14: the [model capabilities](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
include structured output and [pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite)
lists free input/output. The initially considered 2.5 model has restricted legacy
eligibility, so the new-project default is 3.5 Flash-Lite. Eligibility, models and
quota can change; verify the project's actual free quota before use. See Google's
[data-use terms](https://ai.google.dev/gemini-api/terms) and
[REST generation contract](https://ai.google.dev/api/generate-content#v1beta.GenerationConfig).

| Optional bound | Default |
| --- | --- |
| `SUMMARY_MAX_FIELD_CHARS` | 4000 characters per context field |
| `SUMMARY_MAX_SOURCES` | 6 (primary incident plus all selected guidance/research) |
| `SUMMARY_MAX_CONTEXT_CHARS` | 20000 characters of serialized context |
| `SUMMARY_MAX_OUTPUT_CHARS` | 16000 characters |
| `SUMMARY_MAX_OUTPUT_TOKENS` | 4096 tokens |
| `SUMMARY_TIMEOUT_SECONDS` | 30 seconds for the provider HTTP timeout |

Run `flask --app app init-db` against the configured MySQL database after updating.
It creates the additive `evidence_summaries` and `evidence_summary_actions` tables, preserving existing records.
The new table references run and brief and atomically stores validated output,
exact context, server-assigned handle-to-record/revision mappings, fixed request,
UTC timestamp, provider/model/settings, prompt/schema/context versions and SHA-256
effective-input fingerprint. Legacy snapshots without a revision ID retain a null
mapping explicitly. Each source also has a SHA-256 identity of its exact retained
payload, so legacy attachments without embedded database IDs remain attributable
without matching a mutable catalog row. Newer catalog records are never substituted. Only Change Ticket,
title, manually assigned Risk Level and Review Status already saved in the brief
enter change framing. Mutable JSON change descriptions, findings, conclusions and
Pawcket text are excluded.

Inspect [the prompt/schema](services/evidence_summary_contract.py),
[context and persistence](services/evidence_summary.py), and
[Gemini REST adapter](services/gemini_summary.py). Each positive claim requires a
known transmitted field and exact nonempty excerpt. Supported guidance/scope
comparisons require citations to both S1 and a supporting source; all claims must
include S1. This structural rule cannot detect an omitted third source, a misleading
comparison, contradiction, unsupported absence claim or invented frequency when
paired with real excerpts. Missing-information statements
may have no claims or quotations. Unexpected keys, malformed/empty/refused/truncated
responses, invalid references and exceeded bounds are rejected. Excerpt matching
does **not** establish entailment: a real quote can still accompany a false claim.
Operators must review the synthesis; no universal factual accuracy is claimed.

Missing key, quota, network/timeout, validation and storage failures show sanitized
messages; failed writes roll back and do not create a successful generation or
replace earlier saved output. No failed-save cache is kept. Provider calls release
the database transaction and recheck ownership, the completed brief, effective inputs
and latest saved version before saving. A stale completion is discarded; it cannot
replace a newer result. Output and provenance are saved together in a short
transaction, and a failed summary save rolls back without displaying the attempted
output as saved. The separate metadata-only action receipt remains consumed so a
replayed submission cannot retry an external call.

**Reuse and deliberate regeneration:** Open the saved summary and choose **Generate
Evidence Summary · reuse saved** to reuse the latest matching version with zero
provider calls, including when the key is missing or Gemini is unavailable. Choose
**Regenerate Evidence Summary** to request a new immutable saved version. The page
shows its UTC timestamp, without review-status controls or a history interface.
If no matching version exists, the latest saved version is labeled **Historical
saved summary**. It remains readable after input/settings changes or a failed
regeneration; it is never presented as current. Returning to earlier effective
inputs selects their latest matching version, even if a newer historical version
exists for other inputs. Catalog updates alone do not change retained evidence.

The SHA-256 fingerprint uses deterministic sorted-key JSON containing the exact
transmitted retained context and full retained-payload identities, server-owned
source/record/revision mappings, saved change framing, fixed request, actual system
task and schema, prompt/schema/context versions, provider, model, temperature and
output-token setting. API secrets and transport timeout are excluded: neither
changes the requested content. Context bounds are enforced before reuse or calls.
Fingerprints never authorize access; every read/write checks browser/run ownership.
Separate runs of the same Incident Case cannot reuse one another's output.

Each rendered action has a signed random identity bound to browser, run, brief,
effective fingerprint, operation and latest saved version. A durable metadata-only
receipt consumes the action before HTTP; repeating it cannot make another call,
including after failure or restart. A fresh page offers a new deliberate action.
Failed receipts contain no generated output and do not support retry-saving.
Old unsubmitted pages are rejected when inputs or the latest saved version change.
Repeated successful actions reopen storage; the page always selects the latest
appropriate saved version. Concurrent actions for a run are rejected while one is
in progress. No provider retries, failed-save output cache or response cookies exist.

**Deployment scope:** Run exactly one Python server process (threads are supported).
The in-flight guard is process-local, shared across app instances in that process;
it is not a distributed lock. Multiple worker processes or hosts are unsupported
for simultaneous-call prevention. Durable receipts deduplicate sequential replays
across restarts; an action interrupted by a crash stays consumed. This course
implementation deliberately adds no Redis, task queue or distributed infrastructure.
Ownership/input/latest-version checks happen again after HTTP in a fresh short
transaction. Other investigation edits must not be coordinated through multiple
server processes while a summary is being saved.

To demonstrate with a completed investigation: generate once, record the displayed
UTC timestamp, then click Generate again and observe the same saved timestamp.
Click Regenerate from the refreshed page and observe a new saved timestamp/version.
The controlled Flask-client checks assert the exact provider-call and saved-row
counts. The [release record](docs/a5-release-verification.md) includes the actual
Gemini/MySQL verification and its limitations.

Run `python -m pytest tests/test_evidence_summary.py -q` for the controlled-provider
vertical flow (real Flask, retrieval, adapter payload, validation and persistence).
These are simulated provider results, never live intelligence. They cover incident-only,
guidance comparisons, mixed types, missing fields, invalid citations and whole-set
bounds before provider invocation. See [A5.2 context and quality notes](docs/a5-guidance-synthesis.md)
for the included/excluded fields and manual baseline comparison. The [A5.1 audit](docs/a5-incident-summary-audit.md)
and [verification record](docs/a5-incident-summary-verification.md) remain historical.

## Historical A4 implementation and evidence

## Project Overview

InfraRisk Analyzer helps junior sysadmins, network-operations practitioners, and DevOps learners review infrastructure changes before they become outages. It extends the A3 Flask and Flask-SQLAlchemy application with search over information retained in MySQL. Operators can locate public incident lessons and saved Change-Risk Reviews, inspect source evidence, and prepare an Investigation Brief.

Search improves the existing application by replacing manual browsing with normalized keyword queries, combined filters, transparent ranking, sorting, pagination, and retrieval feedback. Public incident summaries remain distinct from fictional proposed IT Changes. A relevant result supports investigation; it does not establish local exposure or approve production work.

The A4 submission includes this README, the [PDF report](docs/submission/InfraRisk-Analyzer-A4.pdf), its [HTML source](docs/submission/a4-submission.html), measured [MySQL verification](docs/a4/verification.json), and [browser verification](docs/a4/browser-verification.json).

## Current Features Through A4

- Homepage and Change Review Board with six fictional IT Changes, manually assigned Risk Levels, mitigations, and Rollback Plans.
- NVD CVE API integration for JSON acquisition and CISA KEV webpage scraping, source attribution, normalization, and graceful source failures.
- MySQL persistence through Flask-SQLAlchemy models; create, read, update, and delete saved reviews and retain selected Evidence Artifacts.
- Guided BIND remediation with inspection, interpretation, a bounded Remediation Plan, local-lab authorization, registered actions, DNS Verification Checks, and recovery.
- Dedicated GET search across multiple fields, Boolean filters, four sorting options, rule-based relevance, ten-result SQL pagination, and clear query/error states.
- Persistent Search Telemetry, reviewed evidence publication, browser-owned investigation history, and immutable evidence copies in completed briefs.
- Responsive navy/teal cards, optional card focus, animated packet paths, keyboard controls, motion pause, and reduced-motion support.

## Search and Retrieval Features

Open `/investigations/search`, enter a keyword or phrase, and press **Search evidence**. The form uses GET; the original query stays in the URL and input. **Clear search and filters** starts a new search. Before a keyword is entered, the screen explains how to search while showing the reviewed library. Submitting only whitespace displays an empty-query message and safely continues library browsing.

Example: `/investigations/search?q=network&source=AWS&sort=relevance&page=1`.

Optional filters are source organization, evidence purpose, incident type, and affected technology. Filters combine with AND and can be changed or cleared in the form. Sorting offers relevance, newest, oldest, and alphabetical title. Each result includes its record type, title, source when applicable, impact or description, match reason, and detail link. The interface reports the result count, current page, and displayed range.

## Search Workflow

```text
GET query and filters
  → preserve original query for display
  → normalize whitespace and case; split into terms
  → validate query, filters, sort, and page
  → retrieve accepted MySQL records with parameterized SQLAlchemy predicates
  → combine keyword and metadata filters
  → rank or sort in SQL
  → COUNT + LIMIT 10 + OFFSET
  → load only the selected page's records
  → display results, range, and Previous/Next navigation
  → persist best-effort Search Telemetry
```

Database querying selects records that satisfy conditions. Information retrieval adds an interpretation of usefulness: searchable field choices, query normalization, relevance signals, match explanations, and precision/recall evaluation. This application implements a small retrieval system on top of relational queries; it does not claim semantic understanding.

## Searchable Information and Design Decisions

| Model | Searchable fields | Filters and metadata | Reason for the choices |
| --- | --- | --- | --- |
| IncidentCase | title, searchable_text, technology, incident_type | source_organization, source_type, incident_type, technology; accepted review status is mandatory | Title describes the event; searchable text captures its operational lesson; technology/type connect the lesson to proposed work. |
| ChangeRiskReview | title, description | Existing Saved Reviews also filter stage, outcome, evidence source/type, and CVE; timestamps and affected-system context remain metadata | Titles and descriptions express the Operator's proposed work. Including notes or audit messages would add incidental matches. |
| EvidenceArtifact | Available through the A3 Saved Reviews retrieval surface | Source, CVE, retrieved_at, and owning review | Retained vulnerability evidence stays attached to its review; A4 mixed search does not present it as an independent incident. |

A4 search includes saved Change-Risk Reviews for a nonempty query when no incident-only filter is active. Source, evidence-purpose, incident-type, or technology filters scope results to reviewed source records because saved reviews do not share those source fields. The interface and record-type labels make this boundary explicit.

Five curated source records are included: three Incident Cases (AWS EBS 2011, AWS S3 2017, Cloudflare 2022) and two Industry Guidance records (IBM and Splunk). The model also supports Research; the initial catalog contains no Research record. Publication date, original URL, snapshot date, review status, and source attribution are metadata rather than extra keyword fields.

## Query Processing and Manning

`normalize_query` removes surrounding and repeated whitespace with `split`/`join`, then applies `casefold`. The original input is retained separately for display and telemetry. Normalized queries are limited to 200 characters. Terms are split on whitespace; every term must match at least one searchable field. A phrase is therefore interpreted as an AND of terms, not a quoted adjacency expression.

This relates to Manning, Raghavan, and Schütze's distinction between **tokenization** (dividing text into useful units) and **normalization** (making superficial variants comparable). This implementation uses simple whitespace tokens, case-insensitive matching, and whitespace normalization. It does not implement a linguistic tokenizer, stemming, punctuation removal, synonym expansion, or an inverted index. SQL column matching uses case-insensitive `ILIKE` semantics; MySQL implements this through SQLAlchemy's lowered `LIKE` expressions. Unicode case-folding and database collation are not a complete language-normalization system.

References: Manning, Raghavan, and Schütze, *Introduction to Information Retrieval*, Chapter 2, [Tokenization](https://nlp.stanford.edu/IR-book/html/htmledition/tokenization-1.html) and [Normalization](https://nlp.stanford.edu/IR-book/html/htmledition/normalization-equivalence-classing-of-terms-1.html).

## Retrieval Strategy, Boolean Filtering, and Ranking

All queries use SQLAlchemy expressions and bound parameters. SQL wildcard characters `%`, `_`, and backslash in user input are escaped so they are searched literally. No raw user input is inserted into manually constructed SQL. For each term, searchable fields combine with OR; terms and selected filters combine with AND. Pending or rejected source records are excluded.

Relevance is computed with SQL CASE expressions before pagination:

| Signal | Source record contribution | Saved review contribution |
| --- | --- | --- |
| Exact normalized title | +1000, plus other matching field signals | 1000 total |
| Title term match | +100 per matching term | +100 if any title term matches |
| Technology term match | +40 per term | Not applicable |
| Incident-type term match | +30 per term | Not applicable |
| Evidence text / description | +10 per evidence-text term | +10 per occurrence, capped at three occurrences per term |

These signals favor explicit event/change names and affected technology over incidental background text. They are review aids, not Risk Levels. Title and stable record identifiers break ties. Alternate ordering uses publication date for source records and update time for saved reviews. Unknown publication dates sort before known dates in oldest-first order.

Filtered source and review projections are combined with SQL `UNION ALL`. The database counts candidates, orders by score/date/title, and applies `LIMIT` and `OFFSET`. Only up to ten selected records are then hydrated. Ten results balance visible context and manageable page length. Previous/Next and a bounded numbered page window preserve every query, filter, and sort parameter. Tests verify that full model rows are loaded only for selected IDs, rather than retrieving all matches and slicing them in Python.

## Search Telemetry

The MySQL `search_telemetry` table stores original query, normalized query, UTC timestamp, total matching result count, filters, sort, page, and a no-result flag. Optional fields support selected case, selected rank, and event type. Investigation activities can identify a case; accurate query-to-click rank attribution is deferred, so activity events leave rank empty. Result count describes all matches before pagination, not just the current page.

Telemetry can identify common queries, zero-result searches, filter refinements, and ranking weaknesses. It can guide synonym suggestions, source coverage, or later recommendations. Search Telemetry intentionally records no identity, IP address, credentials, or contact information. Queries should contain infrastructure keywords, not secrets. A failed telemetry commit is rolled back and reported without discarding the result page.

For submission evidence, `scripts/a4_demo_server.py` exposes a local-only demonstration page for a fixed allowlist of rubric queries. That route reads persisted MySQL rows and is absent from the normal application. The screenshot below shows actual stored search events rather than fabricated history.

## Database Schema

The existing A3 tables remain in MySQL. A4 adds source records, revisions, investigations, briefs, and telemetry. All tables use SQLAlchemy models; the six original IT Changes remain demonstration JSON context, separate from database-backed saved reviews.

| Table | Primary key | Important attributes | Relationships / purpose |
| --- | --- | --- | --- |
| controlled_scenarios | id, integer | key, title, affected-system context | Registers bounded scenarios; one scenario has many reviews. |
| change_risk_reviews | id, UUID string | title, description, notes, workflow_stage/state, outcome, timestamps | scenario_id references controlled_scenarios; parent of retained evidence, preview, and Audit Trail. |
| intelligence_discoveries | review_id | token, query_context, candidates, created_at | review_id references one saved review; latest bounded preview. |
| evidence_artifacts | id, integer | title, description, source, CVE, URL, timestamps, source_data | review_id references saved review; source and identifier unique within review. |
| audit_events | id, integer | event_type, message, created_at | review_id references saved review. |
| incident_cases | id, integer | title, source, type, technology, searchable_text, review status, publication/snapshot metadata | Parent of source revisions, investigation runs, briefs, and optional telemetry selection. |
| evidence_revisions | id, integer | payload JSON, review_status, created_at | incident_case_id references source record; preserves prior source payloads. |
| investigation_runs | id, UUID string | browser_id, state JSON, started_at, updated_at | incident_case_id references source record; retains progress and exact evidence copies. |
| investigation_briefs | id, integer | finding, uncertainty, control, next checks, source snapshot, change_ticket | incident_case_id references source record; change_ticket associates original JSON change context. |
| search_telemetry | id, integer | original/normalized query, created_at, filters, sort, page, result_count, no_results | selected_case_id optionally references incident_cases; selected_rank optional. |

Expanded relationships are documented in [data-model.md](docs/a4/data-model.md). Deleting a saved review cascades only its owned preview, Evidence Artifacts, and Audit Events. Source review revisions preserve accepted evidence while a replacement awaits review.

## Installation Instructions

Use Python 3.10 or newer and an available MySQL database. SQLite is restricted to the automated testing profile; it is not the A4 submission database.

```bash
git clone https://github.com/light-piece/isaaclares-it401-final-project-example.git
cd isaaclares-it401-final-project-example
git switch isaaclares-it401-a4
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Configure `.env` with your own MySQL URI and credentials. The URI format is illustrative; real values are never included in the report. For an SSL-enabled provider such as Aiven, keep its CA certificate in ignored `instance/ca.pem` and add `ssl_ca=/absolute/path/to/instance/ca.pem` to the URI's query string.

```bash
flask --app app init-db
flask --app app seed-bind-scenario
python scripts/a4_verify.py
FLASK_ENV=production flask --app app run --host 127.0.0.1 --port 5000
```

Open `http://127.0.0.1:5000/investigations/search`. `init-db` performs the repository's additive schema initialization: it creates missing A4 tables without deleting A3 records and handles the existing notes-column upgrade. No separate Alembic migration system is installed. The verification script adds twelve clearly labeled fictional lab reviews idempotently and seeds five reviewed source records. Existing user reviews are preserved. The fixed counts in the evaluation describe that submission corpus; adding other records can change results.

## Environment Variables

| Variable | Required / purpose |
| --- | --- |
| DATABASE_URL | Required outside testing. MySQL URI using mysql:// or mysql+pymysql:// with host, database, username, password, and optional TLS settings. |
| SECRET_KEY | Configure a private random value for a deployed application; signs browser sessions. |
| NVD_API_KEY | Required for successful NVD acquisition. Stored search and rubric verification do not call NVD. |
| NVD_API_URL | Optional test endpoint override; defaults to the NVD CVE API. |
| CISA_KEV_URL | Optional test override; defaults to the CISA KEV catalog webpage. |
| BIND_ADAPTER_MODE | deterministic by default; local-docker selects the registered Docker lab. |
| FLASK_ENV | production or development requires MySQL; testing is for offline automated checks. |
| PROTOTYPE_MODE | Optional; enables throwaway visual prototypes only when set to 1. |

The application loads `.env` through python-dotenv. `.env`, `instance/`, local databases, and virtual environments are ignored. API_KEY and AI_SERVICE_API_KEY are legacy placeholders and are not needed for A4 search.

## Reliability and Error Handling

| Condition | Visible behavior / transaction handling |
| --- | --- |
| Before search / empty query | Explains keyword search; safely browses the reviewed library with an explicit empty-query message when submitted. |
| Invalid filter or sort | HTTP 400 with a useful message and the search form preserved. |
| Invalid, negative, or nonexistent page | HTTP 400 with a page hint; retains the entered query. |
| Query or technology filter over 200 characters | HTTP 400 with the length limit. |
| No matching records | HTTP 200 with zero results, broader-query/filter guidance, and clear-search action. |
| Database connection/query failure | Rolls back and returns HTTP 503 with a helpful storage/search message; no traceback in the response. |
| Telemetry failure | Rolls back the failed write; results remain visible with a non-blocking notice. |
| Missing source fields / failed acquisition | Import boundary validates required fields; incomplete or unavailable material does not become accepted evidence. |
| Failed investigation write | Rollback preserves earlier saved progress; completed briefs retain their evidence copies. |

NVD/CISA rate limits, network errors, malformed responses, missing keys, and partial source availability keep understandable A3 error states. A missing CISA result never means a proposed change is safe.

## Search Evaluation

The evaluation ran against the configured **MySQL** database on 2026-10-27 UTC. The judged corpus contains five curated source records and twelve fictional saved lab reviews. Expected relevant records were specified from the Operator's information need before retrieving results. This is a small controlled evaluation, not a claim of broad incident coverage. [Raw measurements](docs/a4/verification.json) and [evaluation details](docs/a4/retrieval-evaluation.md) preserve the returned records.

| Query / intent | Expected useful records | Actual results and ranking | Precision / recall | False positives or misses |
| --- | --- | --- | --- | --- |
| network traffic — EBS traffic-shift incident | AWS EBS 2011 case | One result; expected case first | 1/1 useful; 1/1 expected found | None |
| DNS cutover — student-portal proposed work | DNS Cutover for Student Portal | One saved review, first | 1/1; 1/1 | None |
| BGP — routing-policy incident | Cloudflare 2022 case | One result; expected case first | 1/1; 1/1 | None |
| shared responsibilities — cloud duties | IBM shared-responsibility guidance | One result; expected guidance first | 1/1; 1/1 | None |
| rollback — routing-policy recovery intent | Cloudflare 2022 case | Four results: BIND review, AWS EBS case, Cloudflare case, DNS cutover review; useful case third | 1/4 useful (25%); 1/1 expected found | Three off-intent matches; no expected record missed |
| quantum storage — absent subject | No record expected | Zero results; useful no-results guidance | Precision/recall not applicable to empty expected and returned sets | None |
| rollback + source Cloudflare — refinement | Cloudflare 2022 case | One result; expected case first | 1/1; 1/1 | None |

Precision asks how many returned results are useful for the stated intent; recall asks how many expected useful records were found. The broad rollback query demonstrates that matching a term is insufficient to infer intent. The existing source filter improves this query from 25% to 100% precision in the judged corpus. A future improvement is to suggest source/technology refinements after broad searches, then evaluate their effect with a larger, independently judged dataset. Synonyms and stemming could improve recall for wording variants, but are not implemented.

## Verification

Run automated regression tests and the real MySQL checks separately:

```bash
python -m pytest -q
python scripts/a3_mysql_smoke.py
python scripts/a4_verify.py
```

The automated suite uses SQLite and mocked external services for deterministic regression coverage. The A3 smoke check exercises create/read/update/delete across separate application instances against the configured MySQL database and removes only its own disposable review. The A4 verifier exercises seven judged queries, stored telemetry, invalid/empty searches, literal wildcards, and database pagination against MySQL. Its labeled educational fixture records remain available for demonstration.

The captured evidence reports actual MySQL reads; it is separate from offline unit tests. Browser checks cover desktop and mobile overflow, focus controls, and reduced motion. To reproduce captures, run `python scripts/a4_demo_server.py`, launch local headless Chrome with debugging port 9237, then run `node scripts/a4_capture.mjs`. The documentation server binds only to localhost and adds the fixed-query telemetry evidence page.

## Screenshots

All following captures come from the configured MySQL-backed application. The pagination records are labeled fictional demonstration reviews. Source dates and attribution remain visible in their evidence-detail screens.

### Dedicated search form

![GET search form with keyword, common filters, and additional filters](docs/screenshots/a4-final-search-form.png)

### Keyword results

![Network results identify record type, source, match reason, and evidence link](docs/screenshots/a4-final-results.png)

### Combined Boolean filters

![Keyword plus AWS, Incident Evidence, Network, and storage filters](docs/screenshots/a4-final-filtered.png)

### Relevance ranking

![Rollback query showing title matches before source-text matches](docs/screenshots/a4-final-ranked.png)

### Alphabetical sorting

![DNS results sorted alphabetically by title](docs/screenshots/a4-final-sorted.png)

### Preserved pagination

![Page two of DNS results with Previous link, page count, range, and preserved sort](docs/screenshots/a4-final-pagination.png)

### No-results feedback

![Quantum storage query with zero results and recovery guidance](docs/screenshots/a4-final-no-results.png)

### Persisted MySQL telemetry

![Search Telemetry rows read from MySQL with query, timestamp, count, sort, page, and no-result status](docs/screenshots/a4-final-telemetry.png)

### Invalid-page feedback

![Invalid page number preserves the keyword and displays a useful error](docs/screenshots/a4-final-invalid.png)

### Mobile search results

![390-pixel mobile search results without horizontal page overflow](docs/screenshots/a4-final-mobile.png)

## External Information and Source Provenance

NVD acquisition uses the [NVD CVE API](https://nvd.nist.gov/developers/vulnerabilities); CISA enrichment parses the public [KEV catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog). Operators explicitly retain selected A3 Evidence Artifacts in MySQL. Those acquisition flows remain available; A4 search reads stored data and does not invoke them for every query.

Curated educational snapshots are adapted from the [AWS EBS report](https://aws.amazon.com/message/65648/), [AWS S3 report](https://aws.amazon.com/message/41926/), [Cloudflare postmortem](https://blog.cloudflare.com/cloudflare-outage-on-june-21-2022/), [IBM responsibility documentation](https://cloud.ibm.com/docs/overview?topic=overview-shared-responsibilities), and [Splunk post-incident review documentation](https://help.splunk.com/en/splunk-cloud-platform/alert-and-respond/splunk-on-call/reports/about-the-splunk-on-call-post-incident-review). They are attributed summaries, not live source copies. Industry Guidance is labeled separately from Incident Cases. Source updates are reviewed separately; previous accepted revisions and completed briefs remain explainable.

## Application Organization and Project Structure

```text
app.py                         Flask factory; MySQL configuration
config.py                      Environment profiles; SQLite restricted to testing
extensions.py                  Shared Flask-SQLAlchemy extension
models/__init__.py             Persisted review, source, investigation, telemetry models
                                DecisionSupportRecord stores A6 Operator responses
routes/main.py                 Existing home, CRUD, BIND, external-review routes
routes/incident_evidence.py    Investigation, Evidence Summary, and decision-support routes
services/decision_support.py   Deterministic options, confidence, and feedback persistence
services/incident_investigation.py Search application seam, normalization, feedback, telemetry
services/stored_search.py      Parameterized SQL filtering, scoring, union, pagination
services/evidence_catalog.py   Attributed educational source snapshots
services/evidence_library.py   Publication review and preserved revisions
services/nvd_service.py        External JSON acquisition
services/cisa_kev_service.py   External HTML acquisition and parsing
services/bind_remediation_workflow.py Bounded lab workflow and adapter interfaces
database_commands.py           Additive schema initialization and scenario seed
templates/investigation_search.html GET form, results, states, navigation
templates/workspace_base.html  Shared motion and workspace presentation
static/                       Styles and keyboard/motion interactions
scripts/a3_mysql_smoke.py      Disposable MySQL CRUD verification
scripts/a4_verify.py           MySQL corpus, query judgments, and measured checks
scripts/a4_demo_server.py      Local MySQL documentation server
scripts/a4_capture.mjs         Browser screenshots and PDF rendering
scripts/build_a4_report.py     README-to-HTML submission renderer
tests/                        Route, retrieval, service, workflow regression tests
docs/a4/                      Schema, evaluation, raw verification evidence
docs/screenshots/             Submission screenshots
docs/submission/              Assignment reports and evidence, including A5 and A6 PDFs
```

Search responsibilities are split among request handling, retrieval/service logic, models, and templates. No advanced architecture pattern is required to follow the GET → SQLAlchemy → MySQL → results flow.

## Known Limitations

The following search and workflow limitations remain relevant alongside the A6
decision-support limitations described above.

- Substring matching has no synonyms, stemming, phrase adjacency, typo tolerance, embeddings, or personalization.
- Relevance is rule-based and can rank off-intent title matches above useful background evidence, as the rollback evaluation shows.
- Leading-wildcard LIKE queries and CASE ranking can scan many candidate rows. SQL pagination bounds application memory; it does not provide a full-text index.
- The small curated catalog and fictional reviews support education, not exhaustive vulnerability or incident coverage.
- Newest/oldest ordering mixes source publication dates with saved-review update dates; unknown source dates are disclosed.
- Browser-owned investigations have no authenticated account or cross-device identity. Clearing the session cookie loses access to that browser's investigation history.
- Deterministic BIND adapters simulate local actions by default. The registered Docker adapter is optional; production execution is outside scope.
- Public source summaries are snapshots. Normal searches do not refresh external sources.

## Future Work

Build on the A5 Evidence Summary and A6 decision-support interface by evaluating
recommendations with Operators, improving how Brief questions map to cited
evidence, and collecting verified follow-up outcomes. Use feedback and outcomes
to assess usefulness and, if appropriate, calibrate Evidence Support without
presenting it as a probability of local risk.

For search, evaluate MySQL full-text indexing or a dedicated retrieval index,
query suggestions, source-refinement prompts, and synonym handling against a
larger relevance judgment set. Embeddings and semantic retrieval remain possible
future enhancements. Accurate query-to-click attribution, authenticated accounts,
and personalized ranking require additional identity and privacy design.
