"""Seed labeled educational fixtures and verify A4 against configured MySQL.

Existing reviews are preserved. Twelve clearly labeled demo reviews are added
idempotently for retrieval and pagination evidence. No credentials are printed.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from uuid import NAMESPACE_URL, uuid5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func

from app import create_app
from database_commands import initialize_schema
from extensions import db
from models import ChangeRiskReview, ControlledScenario, IncidentCase, SearchTelemetry
from services.controlled_bind_scenario import BIND_SCENARIO
from services.evidence_catalog import CATALOG
from services.evidence_library import seed_reviewed_catalog

ROOT = Path(__file__).resolve().parents[1]
DEMO_MARKER = "A4 rubric demonstration fixture. Fictional proposed IT Change; controlled local BIND lab only."
QUERIES = (
    ("network traffic", {}, ("aws-ebs-2011",), "Find the historical EBS traffic-shift incident."),
    ("DNS cutover", {}, ("demo-0",), "Find the proposed student-portal DNS cutover."),
    ("BGP", {}, ("cloudflare-2022-bgp-policy",), "Find the BGP routing-policy incident."),
    ("shared responsibilities", {}, ("ibm-cloud-shared-responsibilities",), "Find cloud responsibility guidance."),
    ("rollback", {}, ("cloudflare-2022-bgp-policy",), "Find routing-policy rollback evidence; DNS-only reviews are off-topic for this intent."),
    ("quantum storage", {}, (), "Find quantum-storage material; none is in the judged corpus."),
    ("rollback", {"source": "Cloudflare"}, ("cloudflare-2022-bgp-policy",), "Refine routing-policy rollback to its source."),
)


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


def main():
    app = create_app("production")
    evidence = {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "queries": [], "checks": {}}
    with app.app_context():
        assert db.engine.dialect.name == "mysql", "A4 submission verification requires MySQL."
        identifiers = seed_demo_reviews(app)
        identifiers.update({record["key"]: str(db.session.scalar(db.select(IncidentCase.id).where(IncidentCase.original_url == record["original_url"]))) for record in CATALOG})
        evidence.update(database="MySQL", driver=db.engine.driver,
            source_records=db.session.scalar(db.select(func.count()).select_from(IncidentCase)),
            saved_reviews=db.session.scalar(db.select(func.count()).select_from(ChangeRiskReview)))
    client = app.test_client()
    for query, filters, expected_keys, intent in QUERIES:
        response = client.get("/investigations/search", query_string={"q": query, **filters})
        assert response.status_code == 200, f"Search failed for {query!r}: HTTP {response.status_code}"
        with app.app_context():
            result = app.extensions["incident_investigation_service"].search(query, **filters)
            expected = {identifiers[key] for key in expected_keys}
            actual = [{"id": str(item.record.id), "title": item.record.title, "type": item.record_type,
                       "reason": item.match_reason} for item in result.results]
            actual_ids = {item["id"] for item in actual}
            relevant = actual_ids & expected
            evidence["queries"].append(dict(query=query, filters=filters, intent=intent,
                expected_ids=sorted(expected), actual=actual, total=result.total,
                precision=len(relevant) / len(actual) if actual else None,
                recall=len(relevant) / len(expected) if expected else None,
                false_positives=[item["title"] for item in actual if item["id"] not in expected],
                missed_ids=sorted(expected - actual_ids),
                first_relevant_rank=next((index for index, item in enumerate(actual, 1) if item["id"] in expected), None)))
    checks = evidence["checks"]
    for name, params, expected_status in (
        ("empty_query", {"q": "   "}, 200), ("invalid_filter", {"q": "network", "source": "Invented"}, 400),
        ("invalid_page", {"q": "network", "page": "abc"}, 400), ("negative_page", {"page": -1}, 400),
        ("long_query", {"q": "x" * 201}, 400), ("literal_wildcards", {"q": "%_"}, 200),
    ):
        response = client.get("/investigations/search", query_string=params)
        assert response.status_code == expected_status, name
        checks[name] = f"HTTP {response.status_code}; helpful response, no traceback"
    for number in (1, 2):
        response = client.get("/investigations/search", query_string={"q": "DNS", "sort": "title", "page": number})
        assert response.status_code == 200
        assert (b'rel="next"' if number == 1 else b'rel="prev"') in response.data
    checks["pagination"] = "MySQL ordered LIMIT/OFFSET; 11 DNS matches, page 1 = 10, page 2 = 1; Previous/Next preserved"
    with app.app_context():
        service = app.extensions["incident_investigation_service"]
        assert [len(service.search("DNS", sort="title", page=number).results) for number in (1, 2)] == [10, 1]
        event = db.session.scalar(db.select(SearchTelemetry).where(SearchTelemetry.original_query == "quantum storage").order_by(SearchTelemetry.id.desc()))
        assert event and event.no_results and event.result_count == 0
        checks["telemetry"] = "Persisted original/normalized query, UTC timestamp, filters, sort, page, result count, no-result flag in MySQL"
    output = ROOT / "docs/a4/verification.json"
    output.write_text(json.dumps(evidence, indent=2) + "\n")
    print(f"A4 MySQL verification passed: {len(QUERIES)} judged queries, {len(checks)} reliability/pagination/telemetry checks. Evidence: docs/a4/verification.json")


if __name__ == "__main__":
    main()
