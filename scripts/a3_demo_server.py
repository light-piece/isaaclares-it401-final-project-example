"""Serve a deterministic database-backed A3 browser demo for screenshot capture."""

from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from extensions import db
from models import ChangeRiskReview, ControlledScenario, EvidenceArtifact
from services.bind_remediation_workflow import (
    BindRemediationWorkflow,
    DeterministicAnsibleExecutionAdapter,
    DeterministicDnsVerificationAdapter,
    DeterministicLabInspectionAdapter,
)
from services.controlled_bind_scenario import BIND_SCENARIO


def build_demo_app():
    database_file = tempfile.NamedTemporaryFile(
        prefix="infrarisk-a3-demo-", suffix=".sqlite", delete=False
    )
    database_file.close()
    application = create_app(
        "testing", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_file.name}"}
    )
    with application.app_context():
        db.create_all()
        scenario = ControlledScenario(**BIND_SCENARIO)
        db.session.add(scenario)
        workflow = BindRemediationWorkflow(
            inspection=DeterministicLabInspectionAdapter(),
            ansible=DeterministicAnsibleExecutionAdapter(),
            verification=DeterministicDnsVerificationAdapter(),
        )
        review = ChangeRiskReview(
            id="a3-demo-review",
            scenario=scenario,
            title="Campus resolver recursion review",
            description="Saved review used to demonstrate A3 CRUD and Evidence Artifact retrieval.",
            workflow_stage="complete",
            outcome="completed",
            workflow_state=workflow.open(None).saved_review,
            affected_system_context={
                "name": "bind-lab",
                "role": "BIND DNS server",
                "environment": "controlled local lab",
            },
        )
        review.evidence_artifacts.append(
            EvidenceArtifact(
                title="CVE-2026-1234 · ISC BIND",
                description="Example retained source evidence for the screenshot fixture.",
                source="NVD",
                source_url="https://nvd.nist.gov/",
                external_identifier="CVE-2026-1234",
                retrieved_at="2026-10-01T12:00:00+00:00",
                created_at=datetime(2026, 10, 1, 12, tzinfo=timezone.utc),
                source_data={
                    "description": "Example retained source evidence.",
                    "source_url": "https://nvd.nist.gov/",
                    "retrieved_at": "2026-10-01T12:00:00+00:00",
                    "kev": {"vulnerability_name": "Example known exploitation"},
                },
                query_context={"vendor": "ISC", "product": "BIND", "version": "9.18.24"},
                match_scope="exact-version",
            )
        )
        db.session.add(review)
        db.session.commit()
    return application


if __name__ == "__main__":
    build_demo_app().run(
        host="127.0.0.1", port=int(os.environ.get("A3_DEMO_PORT", "5059"))
    )
