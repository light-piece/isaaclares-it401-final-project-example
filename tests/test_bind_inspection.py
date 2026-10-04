from datetime import datetime

from tests.test_bind_workflow_interface import make_workflow, submit_action


def test_inspection_retains_four_timestamped_local_artifacts():
    workflow = make_workflow()
    page = submit_action(workflow, workflow.open(None), "start").page
    assert page.finding is None
    assert page.evidence == []
    inspected = submit_action(workflow, page, "inspect").page
    assert {artifact["name"] for artifact in inspected.evidence} == {
        "BIND configuration", "Container configuration",
        "Detected product/version", "DNS client observation",
    }
    for artifact in inspected.evidence:
        assert datetime.fromisoformat(artifact["captured_at"]).tzinfo is not None
        assert "simulation" in artifact["provenance"]
        assert artifact["command"]
    assert workflow.open(inspected.saved_review).evidence == inspected.evidence


def test_incomplete_inspection_does_not_unlock_identification():
    from services.bind_remediation_workflow import DeterministicLabInspectionAdapter

    class IncompleteInspection(DeterministicLabInspectionAdapter):
        def inspect(self):
            result = super().inspect()
            result["local_facts"] = result["local_facts"][:2]
            return result

    workflow = make_workflow(inspection=IncompleteInspection())
    page = submit_action(workflow, workflow.open(None), "start").page
    rejected = submit_action(workflow, page, "inspect")
    assert rejected.status_code == 503
    assert rejected.saved_review == page.saved_review
    assert rejected.page.finding is None
    assert "identify" not in rejected.page.actions
