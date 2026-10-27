# Guided BIND Remediation Workflow

## Problem Statement

InfraRisk Analyzer currently presents source-attributed External Intelligence and manually defined Risk Findings, but it stops at “here is the evidence.” A junior Operator still has to determine what the evidence means for an Affected System, decide what should change, construct the remediation, verify the result, and recover if the change fails.

This creates an educational and operational gap. The Operator may click through a recommendation without understanding the system architecture, the command being run, the expected impact, or the Rollback Plan. The project needs one bounded, locally runnable workflow that teaches the complete Change-Risk Review cycle without claiming authority over production changes.

## Solution

Add a guided local DNS lab workflow inspired by the operational diversity and resiliency concerns of the Root Server System. The first implementation uses one intentionally misconfigured BIND DNS system in Docker and a DNS client used for verification.

The Operator must inspect concrete evidence, identify unrestricted recursion, explain why it matters, manually draft a bounded Ansible remediation, review impact and rollback, approve the local lab change, select and run the correct Ansible command, verify DNS behavior with explicit commands, and roll back when verification fails.

The workflow is application-level and adapter-driven. Lab inspection, Ansible execution, and DNS verification are replaceable boundaries. The first implementation may use deterministic local adapters and simulated execution where the real lab is not yet available, but the user-facing workflow must preserve the same observable states.

## Confirmed UX direction · October 26, 2026

Use the Change Review Board's navy panels, teal focus treatment, and animated packet paths across Investigations, Saved Reviews, and Guided BIND Remediation. Card focus highlights the selected content and dims siblings; navigation and workflow actions remain explicit. Keyboard controls, reduced motion, and a motion pause control accompany these effects.

Present one active BIND task first, followed by expandable retained context. Keep the compact stage rail and make the Audit Trail expandable. An adjacent DNS diagram illustrates the intended post-remediation paths: authoritative answers remain available while recursive requests are refused. Label this as expected behavior and show recorded Verification Checks separately, including restored-state evidence after recovery. The presentation preserves every existing inspection, interpretation, plan, authorization, execution, verification, and recovery requirement.

Saved Reviews should use the same card interactions and group individual review details into current context, Operator notes, Evidence Artifacts, and Audit Trail panels. Keep common filters visible and disclose evidence-specific filters under More filters.

## User Stories

1. As an Operator, I want to start a controlled local BIND lab, so that I can learn without affecting production infrastructure.
2. As an Operator, I want to see which systems are in the lab, so that I understand the relationship between the BIND server and the DNS client.
3. As an Operator, I want to inspect the BIND configuration, so that I can find evidence instead of receiving an unexplained finding.
4. As an Operator, I want to inspect the container configuration, so that I can understand how the DNS service is exposed.
5. As an Operator, I want to inspect observed DNS command output, so that I can compare configuration evidence with runtime behavior.
6. As an Operator, I want to identify the Risk Finding supported by the evidence, so that I practice forming an infrastructure diagnosis.
7. As an Operator, I want to explain why unrestricted recursion matters, so that I understand the operational and security consequence before changing anything.
8. As an Operator, I want to see the relevant source facts and local-system facts separately, so that I do not confuse vulnerability evidence with proof of local exposure.
9. As an Operator, I want to manually write an Ansible inventory, so that I learn how the automation targets an Affected System.
10. As an Operator, I want to manually write an Ansible remediation, so that I understand what configuration and service action will change.
11. As an Operator, I want feedback on missing remediation concepts, so that I can improve my draft without receiving an opaque answer.
12. As an Operator, I want to review the predicted impact of the remediation, so that I can anticipate what may break.
13. As an Operator, I want to document a Rollback Plan before approval, so that recovery is considered before execution.
14. As an Operator, I want to approve a bounded local remediation explicitly, so that no system-changing action happens accidentally.
15. As an Operator, I want to select the command that applies the approved playbook, so that I understand how the change is executed.
16. As an Operator, I want to see what the apply command is intended to do, so that I can connect the command to the reviewed Remediation.
17. As an Operator, I want to run a normal DNS verification command, so that I can confirm expected DNS behavior remains available.
18. As an Operator, I want to run a recursion-specific verification command, so that I can confirm the Risk Finding was addressed.
19. As an Operator, I want to interpret verification output, so that “the playbook ran” is not confused with “the system is healthy.”
20. As an Operator, I want the workflow to require a pass/fail conclusion, so that the Change-Risk Review ends with an explicit decision.
21. As an Operator, I want to see a failed verification lead to recovery, so that failure is treated as an expected operational possibility.
22. As an Operator, I want to select the registered rollback command, so that recovery is bounded and understandable.
23. As an Operator, I want to verify the restored state after rollback, so that I know what the recovery actually changed.
24. As an Operator, I want an Audit Trail of inspection, approval, execution, verification, and rollback events, so that another reviewer can understand what happened.
25. As an Operator, I want clear explanations when an action is unavailable, so that the workflow teaches sequencing rather than silently failing.
26. As an Operator, I want the workflow to distinguish local lab execution from production approval, so that I do not mistake the demonstration for a change-management authority.
27. As an Operator, I want future infrastructure types to fit the same concepts, so that the first DNS implementation can grow toward a general infrastructure-risk platform.

## Implementation Decisions

- The first concrete Affected System is one local BIND DNS server running in a controlled Docker environment, paired with a DNS client used for verification.
- The primary Risk Finding is unrestricted DNS recursion, evidenced by BIND configuration, container context, and observed DNS behavior.
- A second vulnerability or image-age finding may be added only after the unrestricted-recursion vertical slice works end to end.
- The workflow uses domain concepts that can support future infrastructure types: System, Evidence Artifact, Risk Finding, Mitigation, Remediation Plan, Ansible Command, Approval Record, Verification Check, Rollback Plan, and Audit Trail event.
- The application must expose an application-level BIND remediation workflow seam. Lab inspection, Ansible execution, and verification are injected or replaceable adapters behind that seam.
- The user-facing workflow is a stateful guided process: setup, inspect, identify, explain, build, review, approve/apply, verify, recover, and complete.
- The prototype established the state-machine decision: an Operator cannot apply before approval, cannot verify before applying, cannot finish after failed verification without recovery, and cannot finish rollback without restored-state verification.
- The Operator must inspect evidence before the application reveals the expected finding interpretation.
- The Operator must manually provide an inventory and remediation draft. Validation should check concepts rather than require one exact YAML formatting style.
- Only registered, bounded Ansible playbooks may be selected for apply or rollback. AI-generated arbitrary shell commands are not part of this workflow.
- Applying and rolling back are permitted only inside the controlled local lab. The workflow must state that it is not a production approval system.
- The apply step must show the command and its purpose before execution. The verification step must show the command, expected evidence, observed evidence, and interpretation opportunity.
- The verification workflow includes at least two checks: expected DNS resolution remains available, and unrestricted recursion is no longer available.
- Rollback restores the previous BIND configuration and is followed by a verification command that demonstrates the restored state.
- NVD and CISA KEV remain the project’s established External Intelligence sources. OSV is optional and must not block the first BIND workflow.
- Stored review data should eventually include Systems, Risk Findings, evidence timestamps, remediation drafts, Approval Records, Verification Checks, Rollback Plans, and Audit Trail events. SQLite is the preferred first persistence layer for local development.
- AI may explain structured evidence and teach the Operator, but deterministic inspection and safety rules remain authoritative for finding detection, playbook selection, approval gates, and execution boundaries.

## Testing Decisions

- Test observable application behavior at the confirmed application-level workflow seam, using deterministic fake adapters for lab inspection, Ansible execution, and DNS verification.
- Do not test the prototype’s DOM structure as production behavior. The prototype is a primary design reference, not the production implementation.
- Test the complete happy path: inspect evidence, identify unrestricted recursion, draft a valid remediation, approve, apply, verify both DNS checks, and complete the review.
- Test the guarded paths: apply before approval is rejected; verification before apply is unavailable; incomplete inventory or remediation is explained; incorrect command choices do not advance the workflow.
- Test failed verification: the workflow requires rollback and does not report success prematurely.
- Test rollback: the registered rollback command is required, the restored-state verification is required, and the Audit Trail records the recovery.
- Test that local lab execution is clearly distinguished from production approval and does not modify the manually assigned Risk Level of an existing IT Change.
- Test validation at the highest available Flask/application seam, following the existing route tests and mocked external-service tests as prior art.
- Test adapter failures as understandable source or execution states rather than uncaught tracebacks.

## Out of Scope

- Operating or connecting to real Root Server System infrastructure.
- Production change approval, production automation, or unattended remediation.
- Arbitrary AI-generated shell commands or unrestricted playbook execution.
- Supporting multiple DNS implementations in the first vertical slice.
- Supporting Knot DNS, NSD, routing systems, cloud infrastructure, remote SSH hosts, or fleet-wide orchestration in the first implementation.
- Fully random AI-generated infrastructure scenarios.
- Automatic recurring remediation without explicit human review.
- Treating NVD, CISA KEV, CVSS, or AI output as proof of local exposure or as an automatic Risk Level decision.
- Building a complete enterprise change-management system.

## Further Notes

- The Root Server System Technical Diversity Report is a source of realistic technology categories and resiliency context, not a specification to reproduce a root server.
- The guided prototype is retained as a throwaway primary reference for the validated workflow. Production code should absorb its state-machine decisions without copying its HTML shell.
- The first successful demonstration should be easy to explain: a junior Operator finds unrestricted recursion, understands the evidence, writes the remediation, previews and approves the command, verifies DNS, and can recover through rollback.
- The project can later generalize the System and adapter model to BIND alternatives such as Knot DNS and NSD, then to additional infrastructure domains.
