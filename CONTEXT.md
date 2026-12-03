# InfraRisk Analyzer Domain Context

InfraRisk Analyzer helps early-career IT operations staff reason about proposed infrastructure changes before they affect production systems. The project focuses on change risk, mitigations, review needs, and rollback readiness rather than automated approval.

## Language

**IT Change**:
A proposed modification to infrastructure, access, network behavior, application deployment, or system configuration.
_Avoid_: Task, ticket, update

**Change Risk**:
The chance that an IT Change could disrupt availability, weaken security, break connectivity, or create operational recovery problems.
_Avoid_: Danger score, severity

**Risk Level**:
A Low, Medium, or High classification that summarizes Change Risk for an IT Change. A Risk Level is a review aid, not an approval decision.
_Avoid_: Severity, score, priority

**Risk Finding**:
A specific concern discovered during review of an IT Change, such as missing rollback steps, broad access impact, or insufficient testing.
_Avoid_: Alert, issue, warning

**Mitigation**:
An action that reduces the likelihood or impact of a Risk Finding before the IT Change proceeds.
_Avoid_: Fix, recommendation, advice

**Affected System**:
The service, server, network segment, cloud resource, account group, or application touched by an IT Change.
_Avoid_: Asset, target, item

**Change Owner**:
The person or team responsible for preparing an IT Change and coordinating its review.
_Avoid_: Assignee, requester, user

**Change Ticket**:
The tracking identifier for an IT Change in a service desk, issue tracker, or change-management workflow.
_Avoid_: Case, issue, task

**Change Type**:
A category that describes the kind of IT Change being reviewed. Assignment 1 uses Firewall, DNS, Access, Patching, Deployment, and Server Config.
_Avoid_: Category, label

**Review Status**:
The current review state of an IT Change. Assignment 1 uses Draft, Needs Review, Ready for Window, and Blocked.
_Avoid_: Approval, progress, state

**Approval Record**:
A record of a human review status or an Operator’s explicit authorization of a bounded local-lab action. An Approval Record never grants production approval authority.
_Avoid_: App approval, decision, permission

**Audit Trail**:
A chronological record of important events in a Change-Risk Review, including inspection, authorization, execution, verification, and recovery when those events occur.
_Avoid_: History, log, activity feed

**Risk Signal**:
A condition that contributes to Change Risk, such as production impact, security exposure, missing rollback steps, or broad user impact.
_Avoid_: Factor, trigger, flag

**Scheduled Window**:
The planned time period when an IT Change is expected to be performed.
_Avoid_: Date, deadline, maintenance time

**Rollback Plan**:
The documented steps for restoring the prior working state if an IT Change causes unacceptable impact.
_Avoid_: Backup plan, undo steps

**Risk Summary**:
A plain-English explanation of the most important Change Risk, Risk Signals, and mitigations for an IT Change.
_Avoid_: AI answer, generated text, description

**Operator**:
The junior sysadmin, network-ops practitioner, or DevOps learner preparing or reviewing an IT Change.
_Avoid_: User, admin, engineer

**Change-Risk Review**:
The structured evaluation of an IT Change to identify Change Risk, required mitigations, review needs, and rollback readiness.
_Avoid_: Approval, audit, scan

**External Intelligence**:
Current, source-attributed information acquired from an external web source that informs a Change-Risk Review. It is distinct from the Operator's reviewed Risk Level.
_Avoid_: Live verdict, automated decision, real-time guarantee

**External Intelligence Snapshot**:
The timestamped External Intelligence retained with an IT Change to show the evidence available when its Change-Risk Review occurred.
_Avoid_: Current state, live record

**External Intelligence Review**:
A CVE-focused Change-Risk Review that relates source-attributed External Intelligence to one selected IT Change. It informs review without changing the IT Change's manually assigned Risk Level.
_Avoid_: Vulnerability scan, automated verdict

**CVE Identifier**:
The standardized identifier for a publicly disclosed cybersecurity vulnerability, used by an Operator to request relevant External Intelligence.
_Avoid_: Vulnerability number, security ticket

**Known Exploited Vulnerability**:
A vulnerability that a trusted source identifies as exploited in the wild. It is evidence that can elevate Change Risk; it is not an automatic decision about an IT Change.
_Avoid_: Confirmed breach, automatic block

**Evidence Artifact**:
A concrete configuration excerpt, container observation, command output, or source record inspected during a Change-Risk Review. An Evidence Artifact supports interpretation but does not make the decision for the Operator.
_Avoid_: Proof without qualification, automatic finding

**Remediation Plan**:
The Operator-authored, reviewable description of a bounded infrastructure change, including its target, intended configuration, service action, predicted impact, and Rollback Plan.
_Avoid_: Automatic fix, generated command

**Verification Check**:
A command with expected evidence, observed evidence, and an Operator interpretation used to decide whether an applied remediation preserved required behavior and addressed its Risk Finding.
_Avoid_: Playbook success, health assumption

**Ansible Command**:
A registered, bounded command that applies or rolls back a reviewed Remediation Plan in the controlled local lab. InfraRisk Analyzer does not accept arbitrary shell commands.
_Avoid_: Free-form command, production automation

**Change Review Board**:
The workspace where an Operator compares proposed IT Changes, filters them by Risk Level and Change Type, and reviews mitigations before escalation.
_Avoid_: Dashboard, explore page, approval board

**Incident Case**:
A source-backed educational record adapted from a public infrastructure incident, outage report, or postmortem. It describes the triggering change, impact, technical cause, and operational lesson. An Incident Case is distinct from an IT Change: the incident has already happened, while an IT Change is proposed work.
_Avoid_: Live incident, private production record, fictional outage

**Reviewed Evidence**:
Source material accepted for educational use after its attribution and summary have been checked. Acceptance does not establish that a proposed IT Change or local Affected System is affected.
_Avoid_: Verified local exposure, approved change

**Industry Guidance**:
Source-attributed operational practices that help interpret an Incident Case or prepare a Change-Risk Review. Industry Guidance does not describe a specific incident unless the source explicitly documents one.
_Avoid_: Incident Case, proof of failure

**Research**:
Source-attributed findings from a documented study or technical investigation that inform a Change-Risk Review. Research remains subject to its stated scope and limitations.
_Avoid_: Incident Case, universal proof

**Evidence Lead**:
A searchable result that may connect an Incident Case or external source record to an IT Change. An Evidence Lead explains why it matched; it is not proof that the affected system has the same condition.
_Avoid_: Alert, verdict, automatic finding

**Investigation Brief**:
A concise human-readable conclusion containing the investigated case or change, source evidence, risk finding, remaining uncertainty, missing control, and recommended next checks.
_Avoid_: Approval decision, incident ticket, score

**Next Review Step**:
A bounded action an Operator can take to reduce uncertainty or examine a Risk Finding before deciding how to proceed with an IT Change.
_Avoid_: Automated mitigation, approval recommendation, generated command

**Evidence Support**:
How directly the current retained evidence supports considering a Next Review Step, including relevant evidence gaps and scope limits. It does not express the probability that a step is correct or that a local system is affected.
_Avoid_: Accuracy score, risk probability, model confidence

**Decision Support Record**:
A timestamped record of the Next Review Step shown to an Operator and the Operator's response, usefulness rating, and optional comment.
_Avoid_: Approval Record, Risk Level, Audit Trail

**Pawcket**:
The fictional orange network-professor cat who guides an investigation through an illustrated, interactive character, brief step-specific hints, purposeful reactions, and optional plain-language explanations. Pawcket may challenge reasoning but never makes an approval decision or attacks the Operator's identity or intelligence.
_Avoid_: Autonomous analyst, approval agent, chatbot verdict

## Product Language

- Application name: **InfraRisk Analyzer**
- Tagline: **Review infrastructure changes before they become outages.**
- Product direction: **Source-backed infrastructure investigation that connects real public incidents to proposed IT Changes**
- Primary audience: **junior sysadmin and network-ops practitioners**
- Primary action: **Start an Investigation**
- Assignment 1 route: **`/explore`, presented as the Change Review Board**
- Assignment 1 data: **six fictional IT Changes: firewall allow rule, DNS cutover, privileged access update, Linux patch window, web app deployment, and SSH hardening config**
- Assignment 1 sorting: **High Risk first, then Medium, then Low**
- Assignment 1 risk method: **Risk Levels are manually assigned in sample data and explained by visible Risk Signals.**
- Assignment 1 homepage: **hero pitch, three capability panels, and a compact sample Risk Summary**
- Assignment 1 board layout: **filter bar, risk count summary, and dense IT Change cards with review metadata**
- Future intelligence direction: **AI-generated Risk Summaries that identify Risk Signals, missing review items, mitigation gaps, and rollback concerns**
- Future persistence direction: **stored IT Changes, Risk Findings, Approval Records, and Audit Trail events**
- A4 search direction: **Search stored Incident Cases and Change Reviews using source, incident type, technology, change trigger, and relevance filters; normal searches read stored records rather than calling external sources.**
- A4 source direction: **Use curated source-specific adapters for public incident and reliability material, with source attribution, retrieval timestamps, manual import review, and preserved historical snapshots.**
- A4 investigation direction: **Investigate a real Incident Case, ask Pawcket for a simple explanation, connect its lesson to a proposed IT Change, and produce an Investigation Brief.**
- Character direction: **Pawcket is an illustrated interactive character with a small set of purposeful reactions, step-specific hints, and backhanded jokes about weak reasoning or suspicious infrastructure, while keeping technical claims precise and respectful.**
- A4 interaction direction: **Mission control with one active investigation step at a time, a compact progress rail, progressive evidence reveal, a dismissible Pawcket guide, and a conclusion that replaces the working panel instead of stacking below it. Search exposes common filters first and groups remaining filters under More filters.**
- Shared UI direction: **Retain the navy, teal, and amber palette while standardizing navigation, typography, spacing, forms, cards, buttons, and notices; support keyboard use, visible focus, readable contrast, reduced motion, and a stacked mobile investigation layout.**
- Investigation continuity: **The Operator can resume the current investigation or start a new one.**
- Assignment 1 disclosure: **Demonstration data, not a production change-management or approval system.**
- Decision boundary: **The application identifies risks and mitigations; it does not approve production changes.**
