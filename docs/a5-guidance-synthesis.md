# A5.2 retained guidance synthesis

Implements [#40](https://github.com/light-piece/isaaclares-it401-final-project-example/issues/40)
on top of #39. Prompt/schema: `evidence-synthesis-v2`; context:
`retained-evidence-v2`. The four-section JSON shape remains compatible with saved
v1 output. Reopening reads each saved artifact's original context and mappings.

## Included context and attribution

Generation reads only the owned completed run and its matching brief. S1 is its
primary retained Incident Case; S2 onward follow the exact retained attachment
order, restricted to Industry Guidance or Research. No catalog joins, source fetch,
additional incident attachment, search or expansion occurs.

Each source transmits the available title, source organization/type, publication,
incident and retrieval dates, technology, triggering change, impact, cause and
operational lesson. Guidance's applicability qualifiers are preserved, including
“Not stated” dates and “Not an incident cause.” Missing/blank optional fields remain
unknown; a suitable primary incident still requires the first slice's complete
mandatory fields. Structured source type identifies what kind of evidence each
handle represents. Only saved Change Ticket, title, Risk Level and Review Status
provide IT Change framing; they establish no local technical conditions.

Every handle maps to its retained revision when present, primary database record
when known, type, title, trusted retained publisher URL and a SHA-256 retained
payload identity. Legacy attachments usually have a revision but no record ID;
older ones may have neither. Their payload identity remains stable without guessing
an ID or looking up a replacement by URL. The identity covers the full retained
payload, while only allowlisted fields and the identity are transmitted.

Pawcket explanations/analogies, prewritten Risk Findings, preventative-control
instructions, missing-control prompts, next checks, searchable text and brief
conclusions are excluded. The operational lesson remains included as selected
source interpretation; it is not independent guidance or a publisher quotation.

Default bounds: six sources, 4000 characters per transmitted field, 20000 characters
of serialized context including source identities and change framing. Configuration
can lower or raise these bounds. All selected records count, including duplicates;
none are silently removed or truncated. Oversized context is rejected before the
provider call, and the Operator is directed to start a narrower investigation.
The completed investigation is never edited to make generation fit.

## Validation and limits

All output passes the existing shape, status, size and strict JSON checks. Claims
require exact nonempty excerpts from known substantive or date fields of known
handles. Identity, title, publisher and source-type metadata alone cannot support a
factual claim. Every claim includes S1; supported guidance and scope comparison
claims additionally include supporting evidence. Insufficient-evidence statements
use limitations and empty claims, without fabricated citations. Incident-only
comparison sections remain insufficient evidence.

The prompt requires meaningful relationships, explicit scope differences and
honest unknowns. It prohibits treating guidance or duplicate reports as additional
incidents, inferring frequency, treating missing documentation as absent controls,
forcing contradictory/unrelated guidance into a finding, generating Mitigations,
and making local applicability or production decisions. Structural checks do not
prove these semantic requirements. In particular, real excerpts can accompany a
false assertion, an omitted relevant source, or an unsupported absence claim.
An Operator must review entailment, relevance, contradiction and scope.

The existing single atomic write stores output, full transmitted selected context,
typed attribution, mapping, versions and fingerprint. Generation releases the read
transaction during the call, then rechecks ownership and the complete effective
input before saving. UI citations link to retained references; publisher links come
from server metadata. Native links and disclosures preserve keyboard interaction,
and the existing wrapping/grid styles preserve desktop/mobile presentation.

## Manual comparison against authored baseline

Manual desk review of controlled-provider examples, 2026-11-14. These are test
fixtures, not actual model generations or evidence of live model quality. Baseline:
the checked-in AWS EBS, IBM responsibility and Splunk review records' authored
`explanation` fields. The following comparisons evaluate usefulness and boundaries
of the output contract; live quality assessment remains release #42 work.

| Example | Authored baseline | Reviewed synthesis / expected quality |
| --- | --- | --- |
| AWS + IBM guidance | AWS explains network detour and replica recovery; IBM separately explains service responsibility tables. | The controlled comparison connects capacity/recovery behavior to assignment of recovery work, while leaving local capacity and service-specific ownership unestablished. Adds a relationship beyond two separate explanations; does not establish IBM guidance governs AWS. |
| No guidance | AWS mechanism explanation only. | Mechanism remains supported; guidance and comparison explicitly unavailable. Useful honest boundary, not an invented comparison. |
| Unrelated/sparse guidance | IBM's general responsibility explanation cannot supply a missing cause or prove local conditions. | Controlled output says no direct relationship is established; missing cause stays missing. No forced finding. |
| Research + guidance | No real Research source exists in the checked-in catalog. | Synthetic limited-service Research fixture stays a distinct type and says local applicability is unknown. Exercises attribution, not a claim about a real study. |
| Conflicting/scope-limited guidance | Separate authored explanation cannot resolve service applicability. | Synthetic guidance limits its recommendation to a different service. Controlled output preserves that limit and leaves applicability unresolved; it supplies no Mitigation or production decision. |
| Missing versus absent control | Authored missing-control fields are review prompts, excluded from context. | “Missing control documentation does not establish that a control was absent.” No invented quotation is required. |
| False claim with genuine excerpt | A real network-cause excerpt is available. | “No rollback control existed” would still be unsupported even with an exact excerpt. Current structural checks can accept such a pairing. Manual entailment review must reject it. |

Relevant and contradictory claims in the tests are intentionally controlled. Tests
cannot demonstrate that the live model will synthesize well. Do not interpret quote
matching or passing fixtures as truthful synthesis guarantees.

## Verification

- Flask summary suite: **43 passed** (32 existing and 11 added cases).
- Full regression suite: **214 passed** in 17.29 seconds, including A4 search,
  investigations, retained revisions and BIND behavior.
- Python `compileall` for configuration, models, routes and services, and
  `git diff --check`: passed. No static typechecking configuration or command is
  present; compilation verifies syntax only.
- Provider transport is controlled in tests; authorization, SQLAlchemy context
  retrieval, validation, atomic storage and page rendering execute normally.
  Live Gemini quality and actual MySQL persistence are not claimed here.

## Standards review

Independent review against starting commit
`b9eb50cf3de78b3540e41adb3e4aeca7ecbe2e92`: **0 findings**.

The diff preserves `CONTEXT.md` terminology, the existing production-decision
boundary, and ADR 0005’s retained-evidence behavior. Legacy attribution uses
retained payload identities without resolving mutable replacement rows. No
documented-standard violations or actionable baseline smells found.

## Spec review

Independent review against issue #40: **0 findings**.

The diff implements retained guidance/research retrieval, stable legacy attribution,
whole-set bounds, versioned synthesis prompt, cross-source citation validation,
atomic provenance storage, historical reopening, and source-linked rendering.
Incident-only behavior remains supported. Flask coverage and documentation address
the requested cases. The manual baseline comparison clearly identifies controlled
examples; live model quality and MySQL proof remain release #42 work. Semantic
correctness limits are disclosed without treating excerpt matching as entailment.

Review totals: Standards **0**, Spec **0**; no outstanding defect on either axis.
