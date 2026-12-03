"""Launch a local SQLite demonstration with a labeled A6 decision-support record."""
from datetime import datetime, timezone
from pathlib import Path
import sys
from uuid import uuid4

from flask import redirect, session, url_for

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from extensions import db
from models import EvidenceSummary, IncidentCase, InvestigationBrief, InvestigationRun
from services.evidence_summary import build_context, fingerprint
from services.evidence_summary_contract import FIXED_REQUEST
from services.gemini_summary import GeminiSummaryProvider


DEMO_BROWSER_ID = "a6-local-demonstration-browser"
SOURCE_EXCERPT = (
    "The operator error deleted the volume, but the volume should have been protected by a deletion policy."
)
app = create_app("testing", {"SECRET_KEY": "local-a6-demonstration-only"})


def seed_demo():
    case = IncidentCase(
        source_organization="AWS",
        source_type="Incident Evidence",
        title="Demonstration: EBS volume deletion incident",
        published_date="2017-09-20",
        original_url="https://aws.amazon.com/message/65648/",
        incident_type="Data loss",
        technology="Amazon EBS",
        triggering_change="An operator deleted a production EBS volume.",
        impact="A production database volume was deleted.",
        cause=SOURCE_EXCERPT,
        lesson="A deletion policy could have protected the volume.",
        searchable_text="EBS deletion protection incident",
        reviewed=True,
        review_status="accepted",
    )
    db.session.add(case)
    db.session.flush()
    run_id = str(uuid4())
    brief = InvestigationBrief(
        incident_case_id=case.id,
        risk_finding="The proposed change could affect data retention if deletion safeguards are not reviewed.",
        uncertainty="The public Incident Case does not establish whether the local Affected System has the same configuration.",
        preventative_control="Review deletion protection before a destructive operation.",
        missing_control="Confirm whether deletion protection and recovery steps are documented for the proposed change.",
        next_checks="Compare the proposed change with the documented deletion policy and recovery procedure.",
        source_organization="AWS",
        source_type="Incident Evidence",
        source_url=case.original_url,
        published_date=case.published_date,
        triggering_change=case.triggering_change,
        impact=case.impact,
        change_ticket="DEMO-A6-01",
        associated_change_title="Demonstration database maintenance change",
        associated_change_risk_level="Medium",
        associated_change_review_status="Needs Review",
    )
    db.session.add(brief)
    db.session.flush()
    snapshot = {
        "title": case.title,
        "source_organization": "AWS",
        "source_type": "Incident Evidence",
        "published_date": case.published_date,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "technology": case.technology,
        "triggering_change": case.triggering_change,
        "impact": case.impact,
        "cause": SOURCE_EXCERPT,
        "lesson": case.lesson,
        "original_url": case.original_url,
        "revision_id": None,
    }
    run = InvestigationRun(
        id=run_id,
        browser_id=DEMO_BROWSER_ID,
        incident_case_id=case.id,
        state={
            "case_id": case.id,
            "stage": "complete",
            "brief_id": brief.id,
            "evidence_snapshot": snapshot,
            "supporting_evidence": [],
        },
    )
    db.session.add(run)
    db.session.flush()
    context, mapping = build_context(run, brief, app.config)
    citation = {"source": "S1", "field": "cause", "excerpt": SOURCE_EXCERPT}
    output = {
        "overview": {"text": "The Incident Case describes a deleted volume and a deletion policy that could have protected it.", "citations": [citation]},
        "key_takeaways": [
            {"concept": "incident_mechanism", "text": "The reported deletion bypassed a safeguard that could have protected the volume.", "citations": [citation]},
            {"concept": "evidence_gaps", "text": "The public account does not establish whether the proposed change shares this condition locally.", "citations": [{"source": "S1", "field": "lesson", "excerpt": case.lesson}]},
        ],
        "incident_mechanism": {"status": "supported", "limitations": "", "claims": [{"text": "The Incident Case attributes the deletion to an operator action and describes a possible policy safeguard.", "citations": [citation]}]},
        "supporting_guidance": {"status": "insufficient_evidence", "limitations": "No supporting Industry Guidance or Research was selected.", "claims": []},
        "scope_differences": {"status": "insufficient_evidence", "limitations": "Only the primary Incident Case is retained for this demonstration.", "claims": []},
        "evidence_gaps": {"status": "insufficient_evidence", "limitations": "The public case does not establish whether the local Affected System has the same condition.", "claims": []},
    }
    digest = fingerprint(context, mapping, GeminiSummaryProvider(app.config))
    summary = EvidenceSummary(
        run_id=run.id,
        brief_id=brief.id,
        output=output,
        context=context,
        source_mapping=mapping,
        fixed_request=FIXED_REQUEST,
        provider="gemini",
        model="demonstration-saved-output",
        prompt_version="evidence-synthesis-v6",
        schema_version="evidence-synthesis-v4",
        context_version="retained-evidence-v2",
        settings={"temperature": 0},
        input_fingerprint=digest,
    )
    db.session.add(summary)
    db.session.commit()
    return run, brief


with app.app_context():
    demo_run, demo_brief = seed_demo()
    DEMO_RUN_ID, DEMO_BRIEF_ID = demo_run.id, demo_brief.id


@app.get("/a6-demo")
def a6_demo():
    session["investigation_browser"] = DEMO_BROWSER_ID
    session.permanent = True
    return redirect(url_for("evidence_summary", run_id=DEMO_RUN_ID, brief_id=DEMO_BRIEF_ID))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5058, debug=False)
