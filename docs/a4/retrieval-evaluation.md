# A4 retrieval evaluation

Measured against the configured MySQL database at **2026-10-27T20:13:27.063525+00:00**. The corpus contains 5 curated source records (three Incident Cases and two Industry Guidance records) and 12 labeled fictional saved BIND reviews. SQLite unit tests are separate from this measurement.

## Method and relevance judgments

Expected records were identified from each Operator information need before searching. Terms combine with AND; fields within a term combine with OR. Filters narrow with AND. SQL CASE ranking and deterministic ties run before LIMIT/OFFSET. All reported judged-query results fit on one ten-record page. No external acquisition occurs during search.

Reproduce with `.venv/bin/python scripts/a4_verify.py` after configuring MySQL. The script preserves existing records and adds labeled educational fixtures idempotently. The frozen results below describe the submission corpus; additional user records may change results. [Raw evidence](verification.json) preserves query parameters, returned records, reasons, precision/recall, and expected IDs.

## Queries and observations

### 1. `network traffic`

**Intent:** Find the historical EBS traffic-shift incident.

**Expected relevant records:** AWS network traffic shift isolated storage nodes.

**Actual order:**
- 1. AWS network traffic shift isolated storage nodes · Incident Case · Incident Case title match

**Precision:** 100% (1/1 useful). **Recall:** 100% (1/1 expected found).

**False positives for this intent:** None.

**Missed relevant records:** None.

**Top-result usefulness:** First useful record appeared at rank 1.

### 2. `DNS cutover`

**Intent:** Find the proposed student-portal DNS cutover.

**Expected relevant records:** DNS Cutover for Student Portal.

**Actual order:**
- 1. DNS Cutover for Student Portal · Change-Risk Review · Change-Risk Review title match

**Precision:** 100% (1/1 useful). **Recall:** 100% (1/1 expected found).

**False positives for this intent:** None.

**Missed relevant records:** None.

**Top-result usefulness:** First useful record appeared at rank 1.

### 3. `BGP`

**Intent:** Find the BGP routing-policy incident.

**Expected relevant records:** Cloudflare outage on June 21, 2022.

**Actual order:**
- 1. Cloudflare outage on June 21, 2022 · Incident Case · Affected technology match

**Precision:** 100% (1/1 useful). **Recall:** 100% (1/1 expected found).

**False positives for this intent:** None.

**Missed relevant records:** None.

**Top-result usefulness:** First useful record appeared at rank 1.

### 4. `shared responsibilities`

**Intent:** Find cloud responsibility guidance.

**Expected relevant records:** Understanding shared responsibilities for IBM Cloud products and services.

**Actual order:**
- 1. Understanding shared responsibilities for IBM Cloud products and services · Industry Guidance · Incident Case title match

**Precision:** 100% (1/1 useful). **Recall:** 100% (1/1 expected found).

**False positives for this intent:** None.

**Missed relevant records:** None.

**Top-result usefulness:** First useful record appeared at rank 1.

### 5. `rollback`

**Intent:** Find routing-policy rollback evidence; DNS-only reviews are off-topic for this intent.

**Expected relevant records:** Cloudflare outage on June 21, 2022.

**Actual order:**
- 1. BIND rollback readiness review · Change-Risk Review · Change-Risk Review title match
- 2. AWS network traffic shift isolated storage nodes · Incident Case · Source evidence text match
- 3. Cloudflare outage on June 21, 2022 · Incident Case · Source evidence text match
- 4. DNS Cutover for Student Portal · Change-Risk Review · Change-Risk Review description match

**Precision:** 25% (1/4 useful). **Recall:** 100% (1/1 expected found).

**False positives for this intent:** BIND rollback readiness review; AWS network traffic shift isolated storage nodes; DNS Cutover for Student Portal.

**Missed relevant records:** None.

**Top-result usefulness:** First useful record appeared at rank 3.

### 6. `quantum storage`

**Intent:** Find quantum-storage material; none is in the judged corpus.

**Expected relevant records:** None in the judged corpus..

**Actual order:**
- No records; the interface recommends a broader term or removing a filter.

**Precision:** Not applicable (no returned results). **Recall:** Not applicable (no expected relevant records).

**False positives for this intent:** None.

**Missed relevant records:** None.

**Top-result usefulness:** No useful result was expected; no ranking claim is made.

### 7. `rollback` · source=Cloudflare

**Intent:** Refine routing-policy rollback to its source.

**Expected relevant records:** Cloudflare outage on June 21, 2022.

**Actual order:**
- 1. Cloudflare outage on June 21, 2022 · Incident Case · Source evidence text match

**Precision:** 100% (1/1 useful). **Recall:** 100% (1/1 expected found).

**False positives for this intent:** None.

**Missed relevant records:** None.

**Top-result usefulness:** First useful record appeared at rank 1.

## Findings and improvement

Precision measures usefulness among returned records; recall measures coverage of the expected relevant set. A string match alone is not a relevance judgment. For the routing-policy intent, the broad `rollback` query returns four lexically related results but only Cloudflare is judged useful: precision is 25%, recall is 100%, and the useful result is third. The BIND title match outranks source-text evidence despite being off-intent. AWS EBS and DNS-cutover results are related operationally but do not answer this specific routing-policy need.

The available `source=Cloudflare` refinement changes this query to one useful result at rank one: 100% precision and recall for the judged set. A future improvement is to suggest source or technology refinements after broad queries and evaluate those suggestions with independent judgments. Synonym expansion or stemming could improve recall for vocabulary variants; neither is currently implemented.

## Telemetry and reproducibility

MySQL stores original and normalized queries, UTC timestamps, total result counts, filters, sorting, page, and no-result status. The zero-result `quantum storage` event was verified in storage. Failed writes are rolled back without losing search results; the failure path is covered by automated tests. Optional selected-case fields support investigation activity; activity rank is left empty unless known.

## Limitations

This is a small, hand-judged educational corpus, not a benchmark for production search. Four narrow queries have perfect measured precision/recall because the relevant records have distinctive wording. This does not establish semantic understanding, broad coverage, or real-world generalization. Normalized substring matching can miss synonyms, spelling variants, and singular/plural differences. Ten-row database pagination bounds response size and application memory; leading-wildcard matching can still scan many database rows.

## Evidence

See the A4 screenshot gallery and installation instructions in the root README, `verification.json`, `browser-verification.json`, and `test-results.txt`. The PDF includes search, filters, ranking, sorting, pagination, no-result feedback, invalid input, actual MySQL telemetry, and mobile captures.
