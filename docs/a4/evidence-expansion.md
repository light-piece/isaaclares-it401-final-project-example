# Reviewed evidence expansion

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

Validation: Flask integration tests cover the four-organization catalog, source review restrictions, immutable completed briefs, case-specific guidance, browser continuity, separate tabs, legacy progress, and failed storage writes. Desktop and 390px browser checks cover the library, details, history, and review queue.
