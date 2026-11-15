# A5.1 audit before implementation

Baseline: A4 commit `39f687dd98957aec8a353df561c7f1ba4db93a0b`; issue #39.
Work continues on new branch `isaaclares-it401-a5`. Existing modified and
untracked artifacts are unrelated and will not be included in this change.

Flask routes render Jinja templates; SQLAlchemy stores Incident Cases, revisions,
browser-owned Investigation Runs and completed Investigation Briefs. MySQL is
required outside the SQLite testing profile. `flask init-db` creates missing
tables without deleting data. ADR 0005 requires exact retained historical evidence.
Runs retain their primary snapshot in JSON; briefs retain Change Ticket, title,
manually assigned Risk Level and Review Status. They do not retain a full change
description or local configuration. Retrieval must use these stored inputs only.

Three capability choices: summarization fits the retained evidence and can expose
limitations; question answering adds arbitrary requests and harder grounding;
classification risks implying an automated Risk Level and adds little to existing
manual review. Choose incident summarization, with four typed sections and exact
field/excerpt citations. One incident cannot establish recurrence, guidance, or
local applicability. Evidence Summary is a UI label beside the Investigation
Brief, distinct from the established Risk Summary domain concept.

Add a small context/validation service, a Gemini REST adapter, an additive
generation table and owned POST/GET routes. The completed brief offers explicit
generation and reopening; saved text is escaped and includes source attribution,
UTC timestamp and expandable validated JSON. No investigation stage changes.
Store output and provenance together: exact bounded context, record/revision
mapping (null revision for legacy retained snapshots), request, model, versions,
settings and effective-input digest. No mutable JSON IT Change data enters context.

Gemini structured output is feasible through the existing requests dependency.
Verify model/free-tier documentation before choosing the default. Use a dedicated
project without billing, public/sanitized inputs, no fallback or automatic retry.
Free-tier data may improve provider products; quotas and eligibility are uncertain.
Only configuration names will be inspected; credentials are never printed.

Risks: prompt injection, plausible but unsupported synthesis, output/schema errors,
quota/timeouts, cross-browser access, and failed database writes. Allowlist inputs,
bound all fields without truncating, validate exact citations, check ownership,
rollback failures and report sanitized messages. Excerpt matching does not prove
entailment. Live provider/MySQL proof remains a release-ticket responsibility.

Order: (1) audit and provider verification; (2) Flask-client red/green tracer with
real retrieval and persistence; (3) malformed/grounding/auth/failure/bounds checks;
(4) adapter and setup docs; (5) affected and full regressions, two-axis review,
commit only this slice. Issue #39 pre-agrees the Flask-client seam: substitute only
the external provider, inspect stored provenance and rendered behavior.
