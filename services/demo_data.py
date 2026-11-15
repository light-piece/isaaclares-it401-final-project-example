"""Recreate labeled educational reviews and source records without replacing work."""
from uuid import NAMESPACE_URL, uuid5

from database_commands import initialize_schema
from extensions import db
from models import ChangeRiskReview, ControlledScenario
from services.controlled_bind_scenario import BIND_SCENARIO
from services.evidence_library import seed_reviewed_catalog

DEMO_MARKER = "A4 rubric demonstration fixture. Fictional proposed IT Change; controlled local BIND lab only."


def seed_demo_reviews(app):
    initialize_schema()
    scenario = db.session.scalar(db.select(ControlledScenario).filter_by(key=BIND_SCENARIO["key"]))
    if scenario is None:
        scenario = ControlledScenario(**BIND_SCENARIO)
        db.session.add(scenario)
        db.session.flush()
    workflow = app.extensions["bind_remediation_workflow"]
    titles = ["DNS Cutover for Student Portal", "BIND rollback readiness review"] + [f"DNS lab review {index:02} · Pagination demonstration" for index in range(1, 11)]
    descriptions = [
        "Proposed DNS cutover for the student portal. Preserve authoritative answers and document a Rollback Plan before changing the controlled lab.",
        "Validate rollback readiness: rollback configuration, verify restored recursive lookup, and interpret the restored-state evidence.",
    ] + ["Pagination demonstration fixture for saved DNS Change-Risk Reviews. Review scope remains the controlled local BIND lab."] * 10
    identifiers = {}
    for index, (title, description) in enumerate(zip(titles, descriptions)):
        identifier = str(uuid5(NAMESPACE_URL, f"infrarisk/a4/rubric-demo/{index}"))
        identifiers[f"demo-{index}"] = identifier
        existing = db.session.get(ChangeRiskReview, identifier)
        if existing:
            if existing.operator_notes != DEMO_MARKER:
                raise RuntimeError("A demo identifier conflicts with an existing record; no existing review was overwritten.")
            continue
        page = workflow.open(None)
        db.session.add(ChangeRiskReview(id=identifier, scenario=scenario, title=title, description=description,
            operator_notes=DEMO_MARKER, workflow_state=page.saved_review, workflow_stage=page.current_stage,
            affected_system_context={"name": scenario.affected_system_name, "role": scenario.affected_system_role,
                                     **scenario.affected_system_context}))
    db.session.commit()
    seed_reviewed_catalog()
    return identifiers

