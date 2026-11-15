"""Rebuild the educational corpus through the public setup command."""
from app import create_app
from extensions import db
from models import ChangeRiskReview, EvidenceRevision, EvidenceSummary, IncidentCase


def test_demo_seed_is_repeatable_preserves_edits_and_supports_stored_search(tmp_path):
    settings = {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'demo.sqlite'}"}
    app = create_app("testing", settings)
    runner = app.test_cli_runner()
    first = runner.invoke(args=["seed-demo-data"])
    assert first.exit_code == 0, first.output
    with app.app_context():
        rows = db.session.scalars(db.select(ChangeRiskReview)).all()
        assert len(rows) == 12
        assert db.session.query(IncidentCase).count() == 5
        assert db.session.query(EvidenceRevision).count() == 5
        assert db.session.query(EvidenceSummary).count() == 0
        assert all("Fictional proposed IT Change" in row.operator_notes for row in rows)
        review = next(row for row in rows if row.title == "DNS Cutover for Student Portal")
        review_id = review.id
        review.description = "Operator revised this fictional example."
        db.session.commit()
    restarted = create_app("testing", settings)
    second = restarted.test_cli_runner().invoke(args=["seed-demo-data"])
    assert second.exit_code == 0, second.output
    with restarted.app_context():
        assert db.session.query(ChangeRiskReview).count() == 12
        assert db.session.query(EvidenceRevision).count() == 5
        assert db.session.get(ChangeRiskReview, review_id).description == "Operator revised this fictional example."
    client = restarted.test_client()
    first_page = client.get("/investigations/search?q=DNS&sort=title")
    second_page = client.get("/investigations/search?q=DNS&sort=title&page=2")
    assert first_page.status_code == second_page.status_code == 200
    assert b'DNS Cutover for Student Portal' in first_page.data
    assert b'rel="next"' in first_page.data and b'rel="prev"' in second_page.data
