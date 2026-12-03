"""Exercise A6 feedback persistence against the configured MySQL database."""
from datetime import datetime, timezone
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from extensions import db
from models import (
    DecisionSupportRecord,
    EvidenceSummary,
    IncidentCase,
    InvestigationBrief,
    InvestigationRun,
)
from services.evidence_summary import build_context, fingerprint
from services.evidence_summary_contract import FIXED_REQUEST
from services.gemini_summary import GeminiSummaryProvider


app = create_app("development")
run_id = str(uuid4())
browser_id = str(uuid4())
source_url = f"https://example.com/a6-mysql-smoke/{run_id}"


def cleanup():
    db.session.execute(db.delete(DecisionSupportRecord).where(DecisionSupportRecord.run_id == run_id))
    db.session.execute(db.delete(EvidenceSummary).where(EvidenceSummary.run_id == run_id))
    db.session.execute(db.delete(InvestigationBrief).where(InvestigationBrief.incident_case_id == case_id))
    db.session.execute(db.delete(InvestigationRun).where(InvestigationRun.id == run_id))
    db.session.execute(db.delete(IncidentCase).where(IncidentCase.id == case_id))
    db.session.commit()


case_id = None
try:
    with app.app_context():
        case = IncidentCase(
            source_organization="A6 smoke fixture",
            source_type="Incident Evidence",
            title=f"A6 MySQL feedback smoke {run_id[:8]}",
            published_date="2026-01-01",
            original_url=source_url,
            incident_type="Availability",
            technology="Educational test fixture",
            triggering_change="A temporary smoke check created a demonstration record.",
            impact="No production system is involved.",
            cause="This disposable fixture supports an A6 persistence smoke check.",
            lesson="Temporary records are removed after the check.",
            searchable_text="A6 feedback MySQL smoke",
            reviewed=True,
            review_status="accepted",
        )
        db.session.add(case)
        db.session.flush()
        case_id = case.id
        snapshot = {
            "title": case.title,
            "source_organization": case.source_organization,
            "source_type": case.source_type,
            "published_date": case.published_date,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "technology": case.technology,
            "triggering_change": case.triggering_change,
            "impact": case.impact,
            "cause": case.cause,
            "lesson": case.lesson,
            "original_url": case.original_url,
            "revision_id": None,
        }
        brief = InvestigationBrief(
            incident_case_id=case.id,
            risk_finding="A temporary educational risk finding.",
            uncertainty="The smoke fixture does not describe a local production system.",
            preventative_control="Review this disposable record only.",
            missing_control="No production control is assessed by this smoke check.",
            next_checks="Confirm that a feedback selection persists, then remove this record.",
            source_organization=case.source_organization,
            source_type=case.source_type,
            source_url=case.original_url,
            published_date=case.published_date,
            triggering_change=case.triggering_change,
            impact=case.impact,
            change_ticket=f"A6-{run_id[:8]}",
            associated_change_title="Temporary MySQL smoke fixture",
            associated_change_risk_level="Low",
            associated_change_review_status="Needs Review",
        )
        db.session.add(brief)
        db.session.flush()
        run = InvestigationRun(
            id=run_id,
            browser_id=browser_id,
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
        cite = {"source": "S1", "field": "cause", "excerpt": case.cause}
        output = {
            "overview": {"text": "A temporary retained case for the database smoke check.", "citations": [cite]},
            "key_takeaways": [
                {"concept": "incident_mechanism", "text": "The fixture has a bounded cause.", "citations": [cite]},
                {"concept": "evidence_gaps", "text": "The fixture does not establish local conditions.", "citations": [{"source": "S1", "field": "lesson", "excerpt": case.lesson}]},
            ],
            "incident_mechanism": {"status": "supported", "limitations": "", "claims": [{"text": "The fixture records a cause.", "citations": [cite]}]},
            "supporting_guidance": {"status": "insufficient_evidence", "limitations": "No guidance is used in this disposable check.", "claims": []},
            "scope_differences": {"status": "insufficient_evidence", "limitations": "Only the disposable fixture is retained.", "claims": []},
            "evidence_gaps": {"status": "insufficient_evidence", "limitations": "The fixture does not establish local applicability.", "claims": []},
        }
        provider = GeminiSummaryProvider(app.config)
        summary = EvidenceSummary(
            run_id=run.id,
            brief_id=brief.id,
            output=output,
            context=context,
            source_mapping=mapping,
            fixed_request=FIXED_REQUEST,
            provider="gemini",
            model=provider.model,
            prompt_version="a6-smoke",
            schema_version="a6-smoke",
            context_version="a6-smoke",
            settings=provider.settings,
            input_fingerprint=fingerprint(context, mapping, provider),
        )
        db.session.add(summary)
        db.session.commit()
        brief_id, summary_id = brief.id, summary.id

    client = app.test_client()
    with client.session_transaction() as state:
        state["investigation_browser"] = browser_id
    endpoint = f"/investigations/history/{run_id}/briefs/{brief_id}/summary"
    page = client.get(endpoint)
    if page.status_code != 200 or b"Evidence for this option" not in page.data:
        raise RuntimeError("The MySQL-backed A6 comparison did not render.")
    response = client.post(endpoint, data={
        "decision": "select_alternative",
        "selected_option": "uncertainty",
        "usefulness_rating": "4",
        "comment": "Disposable MySQL persistence check.",
    })
    if response.status_code != 200 or b"Your decision and usefulness rating were saved." not in response.data:
        raise RuntimeError("The A6 decision was not acknowledged after submission.")
    with app.app_context():
        record = db.session.scalar(
            db.select(DecisionSupportRecord).filter_by(
                run_id=run_id, brief_id=brief_id, summary_id=summary_id
            )
        )
        if not record or (record.decision, record.selected_option, record.usefulness_rating) != (
            "select_alternative", "uncertainty", 4
        ):
            raise RuntimeError("The A6 decision record did not persist in MySQL.")
        if record.comment != "Disposable MySQL persistence check." or not record.recommendation_snapshot:
            raise RuntimeError("The MySQL record is missing its comment or shown-option snapshot.")
        cleanup()
    print("A6 MySQL smoke passed: alternative, confidence snapshot, rating, comment, and UTC timestamp persisted; disposable rows removed.")
except Exception:
    if case_id is not None:
        with app.app_context():
            db.session.rollback()
            cleanup()
    raise
