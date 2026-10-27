# Isaac Lares, COURSE: IT401, Assignment: A3

# Application Name: InfraRisk Analyzer

## Project Overview

**Review infrastructure changes before they become outages.**

InfraRisk Analyzer is a Flask application for junior sysadmins, network-ops practitioners, and DevOps learners. It extends the locally stored Assignment 1 Change Review Board with persistent Change-Risk Reviews: an Operator can inspect a controlled BIND scenario, retain source-attributed External Intelligence, and resume a bounded remediation workflow from MySQL. This submission was verified with the instructor-approved Aiven MySQL fallback after CI-Keys SSH access was unavailable.

The application keeps source facts separate from the Operator's manually assigned Risk Level. External Intelligence informs a Change-Risk Review; it does not approve, block, or modify an IT Change.

> Demonstration data, not a production change-management or approval system. The IT Changes are fictional, and the application is not an approval authority.

## External Information Sources

- **NVD CVE API 2.0** — API endpoint: `https://services.nvd.nist.gov/rest/json/cves/2.0`. The application sends the normalized Operator-provided `cveId`, authenticates with the `NVD_API_KEY` header, and extracts the CVE Identifier, English description, publication date, best available CVSS metric, and NVD record URL.
- **CISA Known Exploited Vulnerabilities catalog** — webpage: `https://www.cisa.gov/known-exploited-vulnerabilities-catalog`. The application retrieves the public HTML catalog with the normalized CVE Identifier as `search_api_fulltext`, parses the expected table, and extracts exact-match vendor/project, product, vulnerability name, dates, required action, and source URL.

NVD supplies the technical vulnerability record. CISA supplies an independent exploitation and remediation signal. Together they support one review question: what current vulnerability evidence should an Operator consider before an infrastructure change proceeds?

## Application Workflow

1. The Operator opens **External Intelligence Review** and selects a locally stored IT Change.
2. The Operator can search by vendor, product, and optional version. NVD returns possible CVE matches and the interface explains why each result appeared.
3. The Operator chooses **Review evidence** for one candidate, or uses the secondary exact-CVE lookup when a CVE is already known.
4. `NvdService` sends the authenticated JSON request to NVD, checks the status code, and normalizes only fields relevant to the review.
5. `CisaKevService` retrieves the CISA webpage only for the selected CVE, cleans table text, matches the exact identifier, and normalizes the useful catalog fields. A short process-local cache reduces repeated catalog requests.
6. The selected local IT Change, NVD evidence, and optional CISA evidence are integrated into one page.
7. Guided questions separate source facts from Operator interpretation: verify applicability, consider the severity or known-exploitation signal, and coordinate mitigation and rollback review.
8. The page shows source attribution, retrieval timestamps, technical details, and explicit limits. External evidence does not change the IT Change's Risk Level, Review Status, Approval Records, or Audit Trail.

### Guided BIND Remediation Lab

The `/bind-remediation` route adds a stateful, local-only learning workflow. An Operator starts a deterministic BIND lab scenario, inspects configuration and runtime evidence, identifies unrestricted recursion, explains its consequence, and manually writes an Ansible inventory, Remediation Plan, and Rollback Plan. The workflow then requires impact review and explicit local-lab approval before it exposes a registered apply command.

After apply, the Operator runs separate normal-resolution and recursion checks, compares expected with observed evidence, and records a pass/fail conclusion. Failed verification requires the registered rollback command and a restored-state verification before the review can close. Inspection, Ansible execution, and DNS verification are replaceable adapters; the current adapters simulate bounded local actions and never invoke arbitrary shell commands or production systems.

## A3 Persistence and Architecture

The application uses Flask routes as the presentation/application boundary,
SQLAlchemy models as the persistence boundary, and replaceable service adapters
for BIND inspection, Ansible execution, DNS verification, NVD acquisition, and
CISA KEV acquisition. The Operator is the single human identity; there is no
authentication or multi-user authorization layer in this educational release.

The database stores durable review metadata and workflow state. Temporary
request/session data includes CSRF tokens, the current browser session, and the
latest External Intelligence candidate preview. A preview is not an Evidence
Artifact until the Operator explicitly selects it. Source retrieval timestamps,
source URLs, query context, and bounded normalized source data are retained with
selected Evidence Artifacts.

The schema and flow diagrams are maintained in
[`docs/a3/er-diagram.md`](docs/a3/er-diagram.md) and
[`docs/a3/application-flow.md`](docs/a3/application-flow.md).

### Schema relationships

- `ControlledScenario` registers the allowed local-lab scenario.
- `ChangeRiskReview` belongs to one scenario and stores title, description,
  Operator notes, workflow stage/outcome, workflow-state JSON, and affected
  system context.
- `IntelligenceDiscovery` is one review-scoped, replaceable candidate preview.
- `EvidenceArtifact` stores selected NVD evidence and optional CISA KEV
  enrichment; `(review_id, source, external_identifier)` is unique.
- `AuditEvent` records creation, workflow transitions, acquisition outcomes,
  evidence retention, edits, and recovery events.

Deleting one review cascades only its review-owned preview, Evidence Artifacts,
and Audit Events. The application never performs a table-wide delete.

### Application information flow

The Operator submits review metadata to Flask, which validates it against the
registered scenario and persists it. Guided workflow actions update the review's
state JSON and append an Audit Trail event. The External Intelligence boundary
normalizes NVD/CISA responses, then stores only explicitly selected evidence.
The Saved Reviews page reads the database and applies stage, outcome, source,
evidence-type, CVE, and text filters before linking back to the owning review.

## Information Model

### Locally stored IT Change

The six fictional records in `data/it_changes.json` provide the review context: `title`, `change_type`, `risk_level`, `affected_system`, `scheduled_window`, `summary`, `risk_signals`, `mitigation`, `rollback_plan`, `change_owner`, `change_ticket`, `review_status`, `approval_records`, and `audit_trail`.

### Request-time External Intelligence

- **NVD evidence** (`NvdEvidence` in `services/nvd_service.py`): `cve_id`, English `description`, `published`, best available `cvss_version`, `cvss_score`, `cvss_severity`, NVD `source_url`, and `retrieved_at`. These fields come from the NVD JSON response.
- **CISA evidence** (`CisaKevEvidence` in `services/cisa_kev_service.py`): `cve_id`, `vendor_project`, `product`, `vulnerability_name`, `date_added`, `due_date`, `required_action`, catalog `source_url`, and `retrieved_at`. These fields come from the CISA HTML table.

The A2 `/intelligence` page does not persist either evidence record. Saved BIND reviews support explicit retention as described below. The application does not infer local exposure from a CVE match.

### Saved BIND review discovery (#20)

Run `flask --app app init-db` to add the discovery and Evidence Artifact tables without removing existing reviews. Open a saved review, start the controlled lab, and inspect it. **Find related vulnerabilities** derives ISC, BIND, and the simulated version from that retained inspection; no CVE Identifier is required.

The search uses NVD's `cpeName` and `isVulnerable` applicability query for the exact version. An empty exact search broadens to the ISC BIND `virtualMatchString`, with version applicability explicitly unconfirmed. Each preview contains at most ten candidates and is not an exhaustive assessment. See the [NVD API documentation](https://nvd.nist.gov/developers/vulnerabilities).

Select candidates and choose **Save selected Evidence Artifacts** to retain bounded normalized source data, query context, match scope, external identifier, source URL, and creation/retrieval timestamps. Saving the same NVD/CVE pair in that review refreshes acquired data while preserving title, description, Operator notes, and original creation time. NVD retrieval time belongs to the preview acquisition, not the later save operation. Retry discovery and select again to acquire a newer NVD snapshot.

CISA KEV is queried only for selected CVEs. An exact match enriches the NVD artifact; an empty or unavailable catalog response never establishes safety. Saving the selection again retries CISA (successful catalog lookups retain the existing 15-minute cache). Stored evidence is labeled **not current**. Failed, empty, broadened, and retry acquisitions are recorded as Audit Events, and the deterministic configuration/DNS review remains available without External Intelligence. Candidate previews are separate from retained Evidence Artifacts and stale previews cannot be saved after a new search or inspection reset.

## Environment Variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Yes for development/production/A3 smoke check | MySQL connection URI using `mysql://` or `mysql+pymysql://`. This submission uses Aiven MySQL; never commit credentials. |
| `NVD_API_KEY` | Yes for a successful NVD lookup | Authenticates requests to NVD. Never commit a real value. |
| `NVD_API_URL` | No | Overrides the NVD endpoint for testing; defaults to the documented NVD API 2.0 endpoint. |
| `CISA_KEV_URL` | No | Overrides the CISA catalog URL for testing; defaults to the public catalog webpage. |
| `SECRET_KEY` | No for the demonstration | Flask secret configuration; the development default must be replaced for a deployed service. |
| `PROTOTYPE_MODE` | No | Set to `1` only to expose the throwaway visual prototype route. |
| `BIND_ADAPTER_MODE` | No | `deterministic` (default) keeps application tests offline; set to `local-docker` to register the checked-in Docker BIND lab. |

`API_KEY` and `AI_SERVICE_API_KEY` remain legacy configuration names and are not used by the A3 workflow. Copy `.env.example` to `.env`, add the NVD key, and keep `.env` uncommitted. The current app also accepts equivalent exported shell variables.

## Installation Instructions

The application supports Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

For A3 development, configure an approved MySQL URI in the environment. Do not
place credentials in source code, screenshots, tests, logs, or commits. The
application rejects SQLite and incomplete MySQL URLs outside testing:

```bash
export DATABASE_URL='mysql+pymysql://operator:password@mysql.example:3306/infrarisk'
export NVD_API_KEY='your-nvd-key'
flask --app app init-db
flask --app app seed-bind-scenario   # optional demo scenario
```

The URI above is illustrative only. This submission was verified with an
instructor-approved Aiven MySQL service. For Aiven, download its CA certificate
to the ignored `instance/ca.pem` file and append
`?ssl_ca=/absolute/path/to/instance/ca.pem` to the URI. `seed-bind-scenario` is
idempotent and does not replace conflicting scenario data. Then start Flask:

```bash
export NVD_API_KEY="your-real-key"
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Run the automated checks with:

```bash
python3 -m pytest -q
```

The tests mock external responses and therefore do not require a network connection or real credential.

To run the real local BIND lab, install Docker Desktop, select the registered
adapter, and start the application. The first start builds the two local
containers under `lab/bind/`; it does not contact production infrastructure:

```bash
export BIND_ADAPTER_MODE=local-docker
python app.py
```

The deterministic adapter remains the default for application-level tests and
offline demonstrations. Both modes use the same workflow gates, registered
commands, Evidence Artifacts, outcomes, persistence, and Audit Trail.

Run the non-destructive MySQL CRUD smoke check after configuring `DATABASE_URL`:

```bash
.venv/bin/python scripts/a3_mysql_smoke.py
```

It initializes the schema, creates one uniquely identified disposable review,
reads and updates it through separate application instances, verifies the update,
and deletes only that record. It never drops tables or truncates data.

## Current Features

- Assignment 1 Change Review Board with local fictional IT Changes, Risk Level filters, review metadata, mitigations, and rollback plans.
- User-controlled External Intelligence discovery by local Change Ticket, vendor, product, and optional version.
- NVD keyword search cards with relevance context, “Why this appeared” explanations, and explicit Review Evidence actions.
- Secondary exact-CVE lookup for vendor advisories or known vulnerability identifiers.
- Authenticated NVD JSON API integration with finite timeouts and normalized evidence.
- CISA KEV public webpage scraping with table-header validation, whitespace cleaning, exact CVE matching, normalized evidence, and process-local caching.
- One combined review page containing local change context, NVD evidence, CISA evidence, source attribution, retrieval timestamps, and guided interpretation.
- Explicit distinction between source facts and Operator judgment; External Intelligence never changes a manually assigned Risk Level.
- Friendly handling for invalid input, unknown Change Tickets, missing credentials, API errors, rate limiting, network failures, empty NVD results, malformed JSON, changed CISA HTML, and partial results.
- Guided local BIND remediation from evidence inspection through a manual Ansible Remediation Plan, impact review, bounded approval, apply, DNS verification, explicit conclusion, rollback, restored-state verification, and Audit Trail.
- Application-level workflow seam with replaceable deterministic inspection, Ansible, and DNS verification adapters.
- MySQL persistence (verified with the approved Aiven fallback) for saved Change-Risk Reviews, controlled scenarios,
  workflow state, retained Evidence Artifacts, and Audit Trail events.
- Saved review CRUD with validation, database failure recovery messaging,
  review/evidence retrieval filters, text search, and clear empty-result behavior.

## Error Handling

The application presents an understandable state instead of exposing a traceback:

- Invalid CVE input is rejected before an outbound request with a format hint.
- Invalid discovery input, empty NVD discovery results, and discovery source failures return guided messages without hiding the manual CVE path.
- An unknown Change Ticket returns a not-found page explaining that the Operator must choose a locally stored IT Change.
- A missing `NVD_API_KEY` returns a configuration message and HTTP 503.
- NVD HTTP 429 returns a retry-later message; other unsuccessful responses, network failures, malformed JSON, or missing response fields return a source-unavailable message.
- An empty NVD result returns a no-record message.
- CISA non-2xx responses, network failures, malformed rows, missing expected table headers, and changed HTML return an unavailable state rather than a false “not listed” claim.
- If NVD succeeds but CISA is unavailable, the page preserves the NVD evidence and clearly says that CISA listing status cannot be determined.
- If CISA succeeds without an exact match, the page says “not listed” only for the queried catalog snapshot and warns that this is not proof of safety or non-exposure.

## Ethical Considerations

The interface attributes NVD and CISA and links back to both source records. NVD requests use the documented API endpoint, an API key, a descriptive User-Agent, and a finite timeout. Operators should respect NVD terms, rate limits, and retry guidance; the application does not poll continuously. CISA requests are limited to the public catalog, use a descriptive User-Agent, and are cached for 15 minutes per catalog URL and CVE in the running process to reduce repeated retrieval.

The scraper extracts only the public table fields needed for a change-risk review and does not collect personal information. The project should continue to follow the source site's `robots.txt`, terms of use, licensing, and reasonable request-frequency constraints if the source changes. Source attribution does not transfer ownership of source data to this project, and External Intelligence is evidence for human review rather than a claim that a system is compromised or vulnerable.

## Design Decisions and Known Limitations

- On the A2 page, NVD and CISA evidence are request-time context. Saved BIND reviews can explicitly retain timestamped External Intelligence Snapshots.
- The 15-minute CISA cache is process-local: it disappears on restart and is not shared between workers.
- External-source schemas, availability, rate limits, and HTML layout can change; the application cannot guarantee freshness or uninterrupted retrieval.
- A CVE match does not establish that the selected Affected System uses the affected product or version.
- NVD's CVSS signal and CISA's Known Exploited Vulnerability status do not automatically raise the local Risk Level or determine approval.
- The six IT Changes and their metadata are demonstration data, and the application is not a production change-management or approval system.
- The BIND inspection, Ansible execution, and DNS verification adapters are
  deterministic simulations; Docker, live Ansible execution, and production
  infrastructure are intentionally deferred.
- There is one implicit Operator identity and no authentication, tenancy, or
  role-based access control.
- Evidence retrieval is bounded field/filter search, not A4 semantic ranking or
  a claim of exhaustive vulnerability assessment.

## Screenshots

The screenshots are checked-in browser captures from the application. The external-review capture was produced with deterministic local source fixtures, so it contains no credential and does not depend on a live source during documentation review.

### Homepage

![InfraRisk Analyzer homepage](docs/screenshots/home-a2-final.png)

### Combined guided review, NVD evidence, and scraped CISA evidence

![External Intelligence Review with guided interpretation, NVD API evidence, and CISA KEV scraped evidence](docs/screenshots/external-intelligence-discovery-final.png)

The combined capture is labeled in-page: the “Guided interpretation” panel demonstrates the integrated review, “NVD API evidence” demonstrates the JSON source, and “CISA KEV catalog evidence” demonstrates the scraped webpage source.

### Change Review Board

![Filtered Change Review Board](docs/screenshots/explore-a2-final.png)

### A3 saved review, retained evidence, and validation

![Saved review retrieval controls](docs/screenshots/a3-saved-reviews.png)

![Saved review detail with retained Evidence Artifact](docs/screenshots/a3-review-detail.png)

![Invalid saved review filter response](docs/screenshots/a3-validation.png)

The A3 submission source is [`docs/submission/a3-submission.html`](docs/submission/a3-submission.html),
with the rendered PDF at [`docs/submission/InfraRisk-Analyzer-A3.pdf`](docs/submission/InfraRisk-Analyzer-A3.pdf).
It documents the MySQL smoke-check procedure, persistence model, CRUD behavior,
retained evidence, validation behavior, and current limitations. Browser captures
are safe local demonstrations; the smoke-check output is the authoritative
evidence for the configured MySQL run.

### Facilitator BIND workflow reference

[`docs/a3/bind-scenario-facilitator-key.md`](docs/a3/bind-scenario-facilitator-key.md)
contains copy/paste-ready, known-valid workflow inputs and expected DNS
interpretations. It is a grading/reference aid; the workflow validates required
concepts rather than requiring students to use the exact wording in the guide.

## A4 retrieval and investigation

A4 opens a reviewed library with source material from AWS, Cloudflare, IBM,
and Splunk. It searches stored Incident Cases, Industry Guidance, Research,
and—when no source-only
filter is selected—stored Change-Risk Reviews. Search supports keyword queries,
source organization, source type, incident type, technology, relevance/newest/
oldest/title sorting, ten-record pagination, and clear no-results guidance.
Searches do not call external websites. Relevance is a transparent rule-based
score: exact and partial title matches lead, followed by bounded technology,
incident-type, and evidence-text matches. Change-Risk Review description matches
receive a bounded repeated-term boost to make ties deterministic. Each result
shows why it matched, and each search writes best-effort Search Telemetry.

The source-backed workflow offers three distinct Incident Cases: the April 2011
AWS EBS disruption, February 2017 AWS S3 disruption, and June 2022 Cloudflare
outage. IBM shared-responsibility documentation and Splunk post-incident review
documentation supply supporting Industry Guidance. Evidence details distinguish
source facts, publication date, local snapshot storage time, curated verification
date, document format, and Pawcket's interpretation. These summaries are curated
adaptations, not live page fetches or full source copies.

The workflow reveals
one investigation step at a time, lets Pawcket explain the technical evidence,
blocks weak Evidence Leads from becoming Risk Findings, and produces an
Investigation Brief with source, uncertainty, missing control, and next checks.
It never treats a public incident as proof of local exposure or as production
approval authority.

Operators can attach guidance and return to multiple investigations through
**Investigation history**. Progress and exact evidence copies are stored in the
database; a signed browser cookie identifies that browser's history. Clearing
the cookie loses access to its history. The cookie uses Flask's default 31-day
permanent-session lifetime; no account or cross-device identity is provided.
Completed briefs retain their original evidence even after a source update.

**Source review queue** stages replacements without changing accepted evidence.
Review the full summary and attribution before accepting or rejecting a specific
revision. Pending or rejected material cannot start a normal investigation.
The initial checked-in catalog has been verified for educational use; browsing
publishes missing catalog entries without overriding existing review decisions.
The featured case's former mixed S3/EBS attribution is corrected in the library;
previously saved briefs keep their recorded attribution.

For an existing database, run `flask --app app init-db` before starting this
version to add the evidence-revision and investigation-run tables. Existing
source and brief tables are preserved. The testing profile initializes these
tables automatically; use a file-backed SQLite override for a demonstration
that survives server restarts.

The data model and five-query evaluation are documented in
[`docs/a4/data-model.md`](docs/a4/data-model.md) and
[`docs/a4/retrieval-evaluation.md`](docs/a4/retrieval-evaluation.md).

### A4 evidence

![Reviewed evidence library across four organizations](docs/screenshots/a4-evidence-library-desktop.png)

![A4 no-results and filter state](docs/screenshots/a4-no-results.png)

![A4 preserved pagination state](docs/screenshots/a4-pagination.png)

![A4 mission-control investigation briefing](docs/screenshots/a4-investigation-brief.png)

The captures are local deterministic demonstrations. They contain no
credentials and do not claim live production authority. Automated regression
coverage is in `tests/test_incident_investigations.py`; run it with
`.venv/bin/pytest -q tests/test_incident_investigations.py`.

## Future work

A4 can add authenticated multi-Operator identity, role-aware review
permissions, real Docker/Ansible adapters, additional infrastructure types,
and semantic retrieval over retained evidence. Those capabilities are not
represented as completed features.

## Project Structure

```text
app.py                       Flask application factory and entry point
config.py                    Environment-aware configuration
data/it_changes.json         Six fictional IT Change records
models/__init__.py           IT Change and Approval Record models
routes/main.py               Home, Change Review Board, and intelligence routes
services/nvd_service.py      NVD JSON acquisition and normalization
services/cisa_kev_service.py CISA HTML acquisition, parsing, normalization, cache
services/bind_remediation_workflow.py Stateful BIND workflow and deterministic adapters
scripts/a3_mysql_smoke.py    Non-destructive MySQL CRUD smoke check
scripts/a3_demo_server.py    Deterministic browser-demo fixture for screenshots
docs/a4/data-model.md        A4 Incident Case, Change Review, and telemetry model
docs/a4/retrieval-evaluation.md Five-query precision/recall and ranking evaluation
templates/                   Shared, board, and External Intelligence views
static/style.css             Responsive presentation
tests/                       Route and service tests with mocked sources
docs/screenshots/            Browser-verification captures
docs/a3/                     A3 ER and application-flow diagrams
docs/submission/             A1, A2, and A3 submission artifacts
```

Project terminology and decisions are documented in [`CONTEXT.md`](CONTEXT.md), [`docs/adr/0002-select-infrarisk-analyzer.md`](docs/adr/0002-select-infrarisk-analyzer.md), and [`docs/adr/0003-use-nvd-and-cisa-kev-for-a2-external-intelligence.md`](docs/adr/0003-use-nvd-and-cisa-kev-for-a2-external-intelligence.md).
