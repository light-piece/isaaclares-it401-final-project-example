import pytest

from app import create_app
from extensions import db
from models import ChangeRiskReview, ControlledScenario, IncidentCase, InvestigationBrief, SearchTelemetry
from services.incident_investigation import AWS_NETWORK_CASE


@pytest.fixture
def app(tmp_path):
    application = create_app("testing", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'a4.sqlite'}"})
    with application.app_context():
        db.create_all()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def start_case(client):
    response = client.post("/investigations", follow_redirects=False)
    assert response.status_code == 303
    with client.application.app_context():
        return db.session.scalar(db.select(IncidentCase))


def test_start_persists_reviewed_source_attributed_aws_snapshot(client):
    case = start_case(client)
    assert case.source_organization == "AWS"
    assert case.reviewed is True
    assert case.retrieved_at is not None
    response = client.get(f"/investigations/{case.id}")
    assert b"Original source" in response.data
    assert b"not a claim about your local Affected System" in response.data


def test_pawcket_humor_targets_reasoning_and_infrastructure_not_the_operator(client):
    response = client.get("/investigations")

    assert response.status_code == 200
    assert b"Networks do not become safer" in response.data
    assert b"you are stupid" not in response.data.lower()
    assert b"your intelligence" not in response.data.lower()


def test_testing_app_startup_initializes_schema_for_manual_server_profile():
    application = create_app("testing")
    response = application.test_client().post("/investigations")
    assert response.status_code == 303


def test_direct_case_entry_can_resume_and_start_fresh(client):
    case = start_case(client)
    with client.session_transaction() as state:
        state.clear()

    case_url = f"/investigations/{case.id}"
    assert client.get(case_url).status_code == 200
    client.post(case_url, data={"action": "discover"})
    client.get("/investigations/search?q=network")
    assert b"Resume investigation" in client.get("/investigations").data
    assert b"Find a credible Evidence Lead" in client.get(case_url).data
    with client.session_transaction() as state:
        assert state["investigation"]["stage"] == "discovery"
        assert state.permanent is True

    response = client.post("/investigations")
    assert response.headers["Location"] == case_url
    assert b"Understand what changed" in client.get(case_url).data


def test_search_normalizes_query_filters_and_records_telemetry(client):
    start_case(client)
    response = client.get("/investigations/search?q=+NETWORK+++TRAFFIC+&source=AWS&incident_type=Network&technology=storage&sort=relevance")
    assert response.status_code == 200
    assert b"AWS network traffic shift isolated storage nodes" in response.data
    assert b"Incident Case title match" in response.data
    with client.application.app_context():
        event = db.session.scalar(db.select(SearchTelemetry))
        assert event.normalized_query == "network traffic"
        assert event.filters["source"] == "AWS"


def test_search_browses_reviewed_library_and_rejects_invalid_filters_and_bad_page(client):
    start_case(client)
    assert client.get("/investigations/search").status_code == 200
    assert client.get("/investigations/search?q=network&source=Invented").status_code == 400
    assert client.get("/investigations/search?q=network&page=0").status_code == 400


def test_reviewed_library_contains_real_material_from_all_four_organizations(client):
    import re

    response = client.get("/investigations/search")
    assert response.status_code == 200
    for source in ("AWS", "Cloudflare", "IBM", "Splunk"):
        filtered = client.get("/investigations/search", query_string={"source": source})
        cards = re.findall(r'<article class="workflow-panel lead-card"[^>]*>(.*?)</article>', filtered.get_data(as_text=True), re.S)
        assert cards, source
        assert all(source in card for card in cards)
        detail = client.get(re.search(r'href="([^"]+)"', cards[0]).group(1))
        assert detail.status_code == 200
        assert b"Original source" in detail.data
        assert b"Snapshot" in detail.data


def test_multiple_investigations_resume_after_restart_without_leaking_to_another_browser(client):
    import re

    first = start_case(client)
    first_url = f"/investigations/{first.id}"
    client.post(first_url, data={"action": "discover"})
    library = client.get("/investigations/search?source=Cloudflare").get_data(as_text=True)
    detail_url = re.search(r'href="(/investigations/evidence/\d+)', library).group(1)
    detail = client.get(detail_url).get_data(as_text=True)
    start_url = re.search(r'action="([^"]+/start)"', detail).group(1)
    response = client.post(start_url)
    cloudflare_url = response.headers["Location"]
    client.post(cloudflare_url, data={"action": "discover"})
    history = client.get("/investigations/history").get_data(as_text=True)
    resume_urls = re.findall(r'href="(/investigations/history/[^"/]+)"', history)
    assert len(resume_urls) == 2

    restarted = create_app("testing", {"SQLALCHEMY_DATABASE_URI": client.application.config["SQLALCHEMY_DATABASE_URI"]}).test_client()
    restarted.set_cookie("session", client.get_cookie("session").value)
    assert b"Find a credible Evidence Lead" in restarted.get(first_url).data
    assert b"Find a credible Evidence Lead" in restarted.get(cloudflare_url).data
    stranger = client.application.test_client()
    assert b"No investigations yet" in stranger.get("/investigations/history").data
    assert stranger.get(resume_urls[0]).status_code == 404


def test_cloudflare_guidance_and_completed_brief_use_case_specific_evidence(client):
    import re

    library = client.get("/investigations/search?source=Cloudflare").get_data(as_text=True)
    detail = client.get(re.search(r'href="(/investigations/evidence/\d+)', library).group(1)).get_data(as_text=True)
    case_url = client.post(re.search(r'action="([^"]+/start)"', detail).group(1)).headers["Location"]
    for action in ("discover", "inspect", "explain"):
        client.post(case_url, data={"action": action})
    explanation = client.get(case_url).get_data(as_text=True)
    assert "BGP" in explanation
    assert "spare bridge" not in explanation
    guidance = client.get("/investigations/search?source=IBM").get_data(as_text=True)
    guidance_detail = client.get(re.search(r'href="(/investigations/evidence/\d+)', guidance).group(1)).get_data(as_text=True)
    attach_url = re.search(r'action="([^"]+/evidence)"', guidance_detail).group(1)
    guidance_id = re.search(r'name="case_id" value="(\d+)"', guidance_detail).group(1)
    assert client.post(attach_url, data={"case_id": guidance_id}).status_code == 303
    client.post(case_url, data={"action": "finding", "lead_strength": "credible"})
    client.post(case_url, data={"action": "control"})
    brief = client.post(case_url, data={"action": "brief", "change_ticket": "CHG-1051"}, follow_redirects=True)
    assert b"Cloudflare" in brief.data
    assert b"IBM" in brief.data
    assert b"Supporting guidance" in brief.data
    assert client.post(attach_url, data={"case_id": guidance_id}).status_code == 409


def test_source_replacement_requires_review_and_preserves_existing_brief(client):
    import re

    case = start_case(client)
    case_url = f"/investigations/{case.id}"
    for action in ("discover", "inspect", "explain"):
        client.post(case_url, data={"action": action})
    client.post(case_url, data={"action": "finding", "lead_strength": "credible"})
    client.post(case_url, data={"action": "control"})
    old_brief = client.post(case_url, data={"action": "brief", "change_ticket": "CHG-1051"}, follow_redirects=True).data

    class UpdatedSource:
        def acquire(self):
            return {**AWS_NETWORK_CASE, "impact": "Revised impact after source review."}

    client.application.extensions["incident_investigation_service"].source_adapter = UpdatedSource()
    staged = client.post("/investigations/import").get_data(as_text=True)
    revision = re.search(r'name="revision_id" value="(\d+)"', staged).group(1)
    detail_url = f"/investigations/evidence/{case.id}"
    assert b"Revised impact after source review" not in client.get(detail_url).data
    assert b"Revised impact after source review" not in client.get("/investigations/search?source=AWS").data
    assert client.post(f"{case_url}/review", data={"decision": "accept", "revision_id": revision}).status_code == 303
    assert b"Revised impact after source review" in client.get(detail_url).data
    assert b"Revised impact after source review" not in client.get(case_url).data
    assert AWS_NETWORK_CASE["impact"].encode() in old_brief
    assert AWS_NETWORK_CASE["impact"].encode() in client.get(case_url).data


def test_pending_rejected_and_guidance_records_cannot_start_incident_investigations(client):
    case_response = client.post("/investigations/import")
    assert case_response.status_code == 200
    with client.application.app_context():
        case_id = db.session.scalar(db.select(IncidentCase)).id
    assert client.get(f"/investigations/{case_id}").status_code == 404
    assert client.post(f"/investigations/{case_id}/start").status_code == 404
    client.post(f"/investigations/{case_id}/review", data={"decision": "reject"})
    assert client.post("/investigations").status_code == 409
    assert client.get(f"/investigations/evidence/{case_id}").status_code == 404
    import re
    guidance = client.get("/investigations/search?source=Splunk").get_data(as_text=True)
    guidance_id = re.search(r'/investigations/evidence/(\d+)', guidance).group(1)
    assert client.post(f"/investigations/{guidance_id}/start").status_code == 422


def test_invalid_revision_cannot_publish_a_different_pending_snapshot(client):
    client.post("/investigations/import")
    with client.application.app_context():
        case_id = db.session.scalar(db.select(IncidentCase)).id
    response = client.post(f"/investigations/{case_id}/review", data={"decision": "accept", "revision_id": "999999"})
    assert response.status_code == 422
    assert client.get(f"/investigations/evidence/{case_id}").status_code == 404
    assert b"Pending-Review" in client.get("/investigations/import").data


def test_two_tabs_for_the_same_case_keep_their_own_progress(client):
    import re

    case = start_case(client)
    case_url = f"/investigations/{case.id}"
    first = re.search(r'name="run_id" value="([^"]+)"', client.get(case_url).get_data(as_text=True)).group(1)
    client.post(f"{case_url}/start")
    second = re.search(r'name="run_id" value="([^"]+)"', client.get(case_url).get_data(as_text=True)).group(1)
    assert first != second
    client.post(case_url, data={"run_id": first, "action": "discover"})
    assert b"Find a credible Evidence Lead" in client.get(case_url, query_string={"run_id": first}).data
    assert b"Understand what changed" in client.get(case_url, query_string={"run_id": second}).data


def test_brief_insert_failure_keeps_previous_saved_progress(client):
    from sqlalchemy import text

    case = start_case(client)
    case_url = f"/investigations/{case.id}"
    for action in ("discover", "inspect", "explain"):
        client.post(case_url, data={"action": action})
    client.post(case_url, data={"action": "finding", "lead_strength": "credible"})
    client.post(case_url, data={"action": "control"})
    with client.application.app_context():
        db.session.execute(text("CREATE TRIGGER reject_brief BEFORE INSERT ON investigation_briefs BEGIN SELECT RAISE(FAIL, 'simulated storage failure'); END"))
        db.session.commit()
    response = client.post(case_url, data={"action": "brief", "change_ticket": "CHG-1051"})
    assert response.status_code == 503
    assert b"Previously saved progress" in response.data
    assert b"Connect this lesson to proposed work" in client.get(case_url).data


def test_previous_session_brief_migrates_into_investigation_history(client):
    case = start_case(client)
    case_url = f"/investigations/{case.id}"
    for action in ("discover", "inspect", "explain"):
        client.post(case_url, data={"action": action})
    client.post(case_url, data={"action": "finding", "lead_strength": "credible"})
    client.post(case_url, data={"action": "control"})
    client.post(case_url, data={"action": "brief", "change_ticket": "CHG-1051"})
    with client.application.app_context():
        brief_id = db.session.scalar(db.select(InvestigationBrief)).id
    with client.session_transaction() as state:
        state.clear()
        state["investigation"] = {"case_id": case.id, "stage": "complete", "brief_id": brief_id}
    assert b"View Investigation Brief" in client.get("/investigations/history").data
    assert b"CHG-1051" in client.get(case_url).data


def test_start_before_browsing_corrects_legacy_aws_attribution(client):
    with client.application.app_context():
        db.session.add(IncidentCase(**{**AWS_NETWORK_CASE,
            "original_url": "https://aws.amazon.com/message/41926/",
            "published_date": "2017-03-01", "reviewed": True, "review_status": "accepted"}))
        db.session.commit()
    response = client.post("/investigations", follow_redirects=True)
    assert b"https://aws.amazon.com/message/65648/" in response.data
    library = client.get("/investigations/search?source=AWS").data
    assert b"2 results" in library
    assert b"Amazon S3 Service Disruption" in library


def test_stale_review_cannot_reverse_an_accepted_snapshot(client):
    from models import EvidenceRevision

    client.post("/investigations/import")
    with client.application.app_context():
        case = db.session.scalar(db.select(IncidentCase))
        revision = db.session.scalar(db.select(EvidenceRevision))
        case_id, revision_id = case.id, revision.id
        with client.application.app_context():
            service = client.application.extensions["incident_investigation_service"]
            service.review_case(db.session.get(IncidentCase, case_id), "accept", db.session.get(EvidenceRevision, revision_id))
        with pytest.raises(ValueError):
            service.review_case(case, "reject", revision)
    assert client.get(f"/investigations/evidence/{case_id}").status_code == 200


def test_search_supports_source_type_and_incident_type_relevance(client):
    start_case(client)
    response = client.get(
        "/investigations/search",
        query_string={"q": "network", "source_type": "Incident Evidence", "incident_type": "Network"},
    )

    assert response.status_code == 200
    assert b"Source type" in response.data
    assert b"AWS network traffic shift isolated storage nodes" in response.data
    assert b"Incident Evidence" in response.data


def test_search_ranks_repeated_change_risk_review_description_matches_deterministically(client):
    start_case(client)
    with client.application.app_context():
        scenario = ControlledScenario(
            key="evaluation",
            title="Evaluation scenario",
            description="Stored records for retrieval evaluation",
            affected_system_name="Evaluation system",
            affected_system_role="Test service",
            affected_system_context={},
        )
        db.session.add(scenario)
        db.session.flush()
        db.session.add_all([
            ChangeRiskReview(
                id="review-rollback-strong",
                scenario_id=scenario.id,
                title="Web App Deployment",
                description="Rollback package and rollback threshold are documented.",
                workflow_state={},
                affected_system_context={},
            ),
            ChangeRiskReview(
                id="review-rollback-weak",
                scenario_id=scenario.id,
                title="Change Review",
                description="Rollback package is documented.",
                workflow_state={},
                affected_system_context={},
            ),
        ])
        db.session.commit()

    with client.application.app_context():
        result = client.application.extensions["incident_investigation_service"].search("rollback")

    review_ids = [item.record.id for item in result.results if item.record_type == "Change-Risk Review"]
    assert review_ids == [
        "review-rollback-strong",
        "review-rollback-weak",
    ]


def test_search_rejects_long_queries_and_preserves_all_navigation_state(client):
    start_case(client)
    response = client.get("/investigations/search?q=" + ("network " * 80))
    assert response.status_code == 400
    assert b"too long" in response.data

    response = client.get(
        "/investigations/search?q=network&source=AWS&source_type=Incident+Evidence&incident_type=Network&technology=storage&sort=title"
    )
    assert response.status_code == 200
    assert b'name="source_type"' in response.data
    assert b'value="title" selected' in response.data


def test_search_reports_database_failure_without_traceback(client, monkeypatch):
    service = client.application.extensions["incident_investigation_service"]

    def fail(*args, **kwargs):
        raise RuntimeError("database offline")

    monkeypatch.setattr(service, "search", fail)
    response = client.get("/investigations/search?q=network")
    assert response.status_code == 503
    assert b"could not be completed" in response.data


def test_weak_lead_cannot_become_a_risk_finding(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    response = client.post(f"/investigations/{case.id}", data={"action": "finding", "lead_strength": "weak"})
    assert response.status_code == 422
    assert b"cannot become a Risk Finding" in response.data
    assert b"not proof" in response.data


def test_happy_path_creates_a_source_linked_investigation_brief(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    client.post(f"/investigations/{case.id}", data={"action": "explain"})
    client.post(f"/investigations/{case.id}", data={"action": "finding", "lead_strength": "credible", "uncertainty": "Local capacity is unknown."})
    client.post(f"/investigations/{case.id}", data={"action": "control", "preventative_control": "Test redundant capacity."})
    response = client.post(f"/investigations/{case.id}", data={"action": "brief", "change_ticket": "CHG-1051"}, follow_redirects=True)
    assert b"Investigation Brief" in response.data
    assert b"Local capacity is unknown" in response.data
    assert b"Test redundant capacity" in response.data
    with client.application.app_context():
        brief = db.session.scalar(db.select(InvestigationBrief))
        assert brief.incident_case_id == case.id
        assert brief.source_url == AWS_NETWORK_CASE["original_url"]
        assert brief.triggering_change == AWS_NETWORK_CASE["triggering_change"]
        assert brief.impact == AWS_NETWORK_CASE["impact"]
        assert brief.change_ticket == "CHG-1051"
        assert brief.associated_change_risk_level == "High"
        assert brief.associated_change_review_status == "Ready for Window"


def test_thin_evidence_ends_without_a_risk_finding_or_claim_of_safety(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    client.post(f"/investigations/{case.id}", data={"action": "explain"})
    response = client.post(
        f"/investigations/{case.id}",
        data={"action": "finding", "lead_strength": "thin"},
    )

    assert response.status_code == 303
    response = client.get(f"/investigations/{case.id}")
    assert b"Insufficient evidence" in response.data
    assert b"does not establish safety, exposure, or approval" in response.data
    with client.application.app_context():
        assert db.session.scalar(db.select(InvestigationBrief)) is None


def test_investigation_does_not_change_the_associated_it_change(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    client.post(f"/investigations/{case.id}", data={"action": "explain"})
    client.post(f"/investigations/{case.id}", data={"action": "finding", "lead_strength": "credible"})
    client.post(f"/investigations/{case.id}", data={"action": "control"})
    client.post(f"/investigations/{case.id}", data={"action": "brief", "change_ticket": "CHG-1051"})

    response = client.get("/explore")
    assert b"CHG-1051" in response.data
    assert b"Ready for Window" in response.data
    assert b"High Risk" in response.data


def test_import_holds_snapshot_until_operator_accepts_it(client):
    response = client.post("/investigations/import")
    assert response.status_code == 200
    assert b"Pending-Review" in response.data
    with client.application.app_context():
        case = db.session.scalar(db.select(IncidentCase))
        case_id = case.id
        assert case.review_status == "pending-review"
        assert case.reviewed is False
        assert client.get(f"/investigations/search?q=network").status_code == 200
        assert b"No reviewed records matched" in client.get("/investigations/search?q=network&source=AWS").data
    response = client.post(f"/investigations/{case_id}/review", data={"decision": "accept"})
    assert response.status_code == 303
    with client.application.app_context():
        accepted = db.session.get(IncidentCase, case_id)
        assert accepted.review_status == "accepted"
        assert accepted.reviewed is True
    assert b"AWS network traffic shift isolated storage nodes" in client.get("/investigations/search?q=network").data


def test_import_is_idempotent_and_reject_keeps_case_out_of_search(client):
    first = client.post("/investigations/import")
    assert first.status_code == 200
    second = client.post("/investigations/import")
    assert second.status_code == 200
    with client.application.app_context():
        cases = db.session.scalars(db.select(IncidentCase)).all()
        assert len(cases) == 1
        case_id = cases[0].id
    response = client.post(f"/investigations/{case_id}/review", data={"decision": "reject"})
    assert response.status_code == 303
    assert b"No reviewed records matched" in client.get("/investigations/search?q=network&source=AWS").data


def test_import_reports_malformed_and_unavailable_source_without_traceback(client):
    class MalformedAdapter:
        def acquire(self):
            return {"title": "missing the rest"}

    service = client.application.extensions["incident_investigation_service"]
    service.source_adapter = MalformedAdapter()
    response = client.post("/investigations/import")
    assert response.status_code == 503
    assert b"missing required fields" in response.data

    class UnavailableAdapter:
        def acquire(self):
            raise OSError("offline")

    service.source_adapter = UnavailableAdapter()
    response = client.post("/investigations/import")
    assert response.status_code == 503
    assert b"source is unavailable" in response.data
