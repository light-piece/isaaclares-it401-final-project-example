"""Curated educational evidence, checked against the linked original sources.

No network calls occur on import. ``verified_at`` records curated verification,
not live retrieval, source publication, or acceptance of a local Change Review.
Publication dates are used only when stated on the source page; an incident date
or documentation update date is not substituted for a publication date.

The explanation and review fields are educational interpretations for Pawcket.
Risk findings describe potential applicability, not verified local exposure.
Missing controls are review prompts, not claims that a provider had no controls.
Consumers should copy records before modifying them and explicitly select model
fields when persisting them: these full records include teaching and provenance
metadata. CATALOG is a tuple; its dictionaries are ordinary mutable dictionaries.
"""

VERIFIED_AT = "2026-10-26"
VERIFICATION_TYPE = "curated verification"

CATALOG = (
    {
        "key": "aws-ebs-2011",
        "source_organization": "AWS",
        "source_type": "Incident Evidence",
        "document_format": "Incident report",
        "title": "AWS network traffic shift isolated storage nodes",
        "source_title": "Summary of the Amazon EC2 and Amazon RDS Service Disruption in the US East Region",
        "published_date": "2011-04-29",
        "incident_date": "2011-04-21",
        "original_url": "https://aws.amazon.com/message/65648/",
        "incident_type": "Network",
        "technology": "Amazon EBS, EC2, network routing and replicated block storage",
        "triggering_change": (
            "A primary-network capacity upgrade incorrectly shifted EBS traffic "
            "onto the lower-capacity secondary network instead of the other primary router."
        ),
        "impact": (
            "EBS volumes became unavailable for reads and writes in one US East "
            "Availability Zone; EBS API disruption also reached other zones in the region."
        ),
        "cause": (
            "Network overload isolated replicas. Re-mirroring exhausted free storage, "
            "and retries, a race condition, and control-plane resource exhaustion amplified recovery problems."
        ),
        "lesson": "Validate the actual traffic destination, spare capacity, and recovery behavior before a network shift.",
        "searchable_text": (
            "AWS EBS EC2 April 2011 network capacity upgrade traffic shift redundant "
            "router replication re-mirroring storage isolation rollback"
        ),
        "availability": "curated historical snapshot",
        "verified_at": VERIFIED_AT,
        "verification_type": VERIFICATION_TYPE,
        "explanation": (
            "The detour sent traffic down a smaller road. Storage replicas lost contact, "
            "then their rush to make replacement copies ran out of room. Restoring the "
            "road did not instantly clear the storage backlog."
        ),
        "risk_finding": "A proposed traffic shift could isolate replicas if the receiving path cannot carry the load.",
        "preventative_control": "Stage the shift with destination and capacity checks, stop thresholds, and a rehearsed Rollback Plan.",
        "missing_control": "For a related IT Change, request evidence that the intended receiving path and replication headroom were tested.",
        "next_checks": "Inspect routing diffs, measure receiving-path load, and rehearse replica recovery under constrained capacity.",
    },
    {
        "key": "aws-s3-2017-maintenance",
        "source_organization": "AWS",
        "source_type": "Incident Evidence",
        "document_format": "Incident report",
        "title": "Summary of the Amazon S3 Service Disruption in the Northern Virginia (US-EAST-1) Region",
        "published_date": "Not stated",
        "incident_date": "2017-02-28",
        "original_url": "https://aws.amazon.com/message/41926/",
        "incident_type": "Configuration",
        "technology": "Amazon S3 index and placement subsystems, operational maintenance tooling",
        "triggering_change": "An incorrect command input during billing-system debugging removed more servers than intended.",
        "impact": "S3 requests failed in US-EAST-1, affecting dependent AWS services while index and placement subsystems restarted.",
        "cause": (
            "The tool allowed excessive capacity removal. Large-scale restarts and "
            "metadata safety checks took longer than expected."
        ),
        "lesson": "Enforce minimum-capacity safeguards in maintenance tools and test recovery at realistic scale.",
        "searchable_text": (
            "AWS S3 February 2017 maintenance command incorrect input server removal "
            "billing index placement subsystem capacity restart dependency"
        ),
        "availability": "curated historical snapshot",
        "verified_at": VERIFIED_AT,
        "verification_type": VERIFICATION_TYPE,
        "explanation": (
            "A command meant to remove a few servers removed too many. The systems "
            "that locate objects and place new ones needed restarts before requests "
            "could work again. A familiar playbook still needs limits on what its tools can remove."
        ),
        "risk_finding": "A maintenance command could remove essential capacity when its permitted scope exceeds the reviewed IT Change.",
        "preventative_control": "Enforce removal-rate limits and minimum healthy capacity, with a preview of the affected resources.",
        "missing_control": "Check whether the local tool refuses operations that cross a minimum-capacity threshold.",
        "next_checks": "Inspect command parameters, validate dependency capacity floors, and time a representative subsystem recovery.",
    },
    {
        "key": "cloudflare-2022-bgp-policy",
        "source_organization": "Cloudflare",
        "source_type": "Incident Evidence",
        "document_format": "Postmortem",
        "title": "Cloudflare outage on June 21, 2022",
        "published_date": "2022-06-21",
        "incident_date": "2022-06-21",
        "original_url": "https://blog.cloudflare.com/cloudflare-outage-on-june-21-2022/",
        "incident_type": "Network",
        "technology": "BGP routing policy, site-local prefixes, Multi-Colo PoP (MCP) spine routers",
        "triggering_change": "A BGP community standardization change reordered routing-policy terms on MCP spines.",
        "impact": "Nineteen data centers went offline; the affected locations handled about half of total requests.",
        "cause": (
            "Site-local advertisement terms moved after an explicit rejection term, "
            "withdrawing needed prefixes. Earlier rollout stages did not exercise MCP architecture."
        ),
        "lesson": "Test policy order and include every affected architecture in early rollout stages.",
        "searchable_text": (
            "Cloudflare June 21 2022 BGP network configuration policy term order "
            "prefix withdrawal MCP spine staged rollout commit-confirm rollback"
        ),
        "availability": "curated historical snapshot",
        "verified_at": VERIFIED_AT,
        "verification_type": VERIFICATION_TYPE,
        "explanation": (
            "Routing rules run in order. A reject rule moved ahead of the rules that "
            "advertised essential addresses. The rollout looked healthy on an older "
            "architecture, then failed when it reached the MCP locations."
        ),
        "risk_finding": "A routing-policy rollout can withdraw essential prefixes if its initial test sites omit the affected architecture.",
        "preventative_control": "Check effective policy order, use representative canaries, and provide automatic commit-confirm rollback.",
        "missing_control": "Check for architecture coverage in the rollout plan; peer review and staging alone do not establish that coverage.",
        "next_checks": "Evaluate expected prefix advertisements, test an MCP-equivalent canary, and verify recovery access and rollback ownership.",
    },
    {
        "key": "ibm-cloud-shared-responsibilities",
        "source_organization": "IBM",
        "source_type": "Industry Guidance",
        "document_format": "Technical documentation",
        "title": "Understanding shared responsibilities for IBM Cloud products and services",
        "published_date": "Not stated",
        "incident_date": "Not applicable",
        "original_url": "https://cloud.ibm.com/docs/overview?topic=overview-shared-responsibilities",
        "incident_type": "Configuration",
        "technology": "IBM Cloud service responsibility models, IaaS, managed services, IAM and disaster recovery",
        "triggering_change": "Applicability: planning cloud configuration, patching, access, or recovery work; no incident is reported.",
        "impact": "Applicability: identify which operational tasks belong to the customer, IBM, or both; no outage impact is reported.",
        "cause": "Not an incident cause. Responsibility assignments vary by product model and resource layer.",
        "lesson": "Consult the applicable service responsibility matrix before assigning change and recovery work.",
        "searchable_text": (
            "IBM Cloud industry guidance shared responsibility customer provider "
            "IaaS managed services configuration patching IAM backup disaster recovery ownership"
        ),
        "availability": "curated historical snapshot",
        "verified_at": VERIFIED_AT,
        "verification_type": VERIFICATION_TYPE,
        "explanation": (
            "Cloud hosting does not assign every job to the provider. IBM's tables "
            "divide the work by service model and resource. Find your service's table "
            "before assuming someone else owns the patch, configuration, or recovery step."
        ),
        "risk_finding": "A proposed cloud IT Change may leave essential work unassigned when provider and customer duties are assumed.",
        "preventative_control": "Record a named owner for each applicable duty using the service-specific responsibility matrix.",
        "missing_control": "Check for an agreed responsibility map; this guidance does not establish a local ownership gap.",
        "next_checks": "Identify the service model, confirm service-specific duties, and have the Change Owner acknowledge recovery responsibilities.",
    },
    {
        "key": "splunk-on-call-post-incident-review",
        "source_organization": "Splunk",
        "source_type": "Industry Guidance",
        "document_format": "Technical documentation",
        "title": "Create a post-incident review report",
        "published_date": "Not stated",
        "incident_date": "Not applicable",
        "original_url": (
            "https://help.splunk.com/en/splunk-cloud-platform/alert-and-respond/"
            "splunk-on-call/reports/about-the-splunk-on-call-post-incident-review"
        ),
        "incident_type": "Configuration",
        "technology": "Splunk On-Call post-incident review reports, timelines and action items",
        "triggering_change": "Applicability: preparing a review after an incident or using prior reviews to plan an IT Change.",
        "impact": "Applicability: document customer impact and response history; this documentation reports no specific outage.",
        "cause": "Not an incident cause. The documentation explains reporting and analysis, not a particular service failure.",
        "lesson": "Use timeline evidence, contextual notes, and actionable follow-up to turn an incident account into operational learning.",
        "searchable_text": (
            "Splunk On-Call industry guidance post-incident review report timeline "
            "customer impact notes alerts response action items follow-up"
        ),
        "availability": "curated historical snapshot",
        "verified_at": VERIFIED_AT,
        "verification_type": VERIFICATION_TYPE,
        "explanation": (
            "A restored service is the start of the review. Splunk's report collects "
            "events, context, customer impact, and action items. Use that evidence to "
            "explain what should change before the next maintenance window."
        ),
        "risk_finding": "A proposed IT Change may repeat an unresolved weakness if prior incident follow-up has not been checked.",
        "preventative_control": "Link relevant review evidence to the IT Change and assign owners and completion checks to follow-up actions.",
        "missing_control": "Check for evidence-backed follow-up; the source does not prove any local team skipped a review.",
        "next_checks": "Compare the event timeline with change logs, confirm customer impact, and verify relevant action items were completed.",
    },
)

# Keep the full first record available for adapters; select persistence fields there.
AWS_NETWORK_CASE = CATALOG[0]

__all__ = ("CATALOG", "AWS_NETWORK_CASE", "VERIFIED_AT", "VERIFICATION_TYPE")
