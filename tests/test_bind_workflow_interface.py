from services.bind_remediation_workflow import (
    BindRemediationWorkflow,
    DeterministicAnsibleExecutionAdapter,
    DeterministicDnsVerificationAdapter,
    DeterministicLabInspectionAdapter,
)
from services.explanation_service import GroundedExplanationService


def make_workflow(*, inspection=None, ansible=None, verification=None):
    return BindRemediationWorkflow(
        inspection=inspection or DeterministicLabInspectionAdapter(),
        ansible=ansible or DeterministicAnsibleExecutionAdapter(),
        verification=verification or DeterministicDnsVerificationAdapter(),
        token_secret=b"test-token-secret",
    )


class ExplanationDouble:
    def __init__(self, result):
        self.result = result
        self.context = None

    def generate(self, context):
        self.context = context
        return self.result


VALID_EXPLANATION = {
    "summary": "The local evidence supports the selected Risk Finding.",
    "why_it_matters": "Unrestricted recursion can serve unintended clients and consume capacity.",
    "verification_guidance": "Interpret normal resolution and recursion Verification Checks together.",
    "rollback_guidance": "Use the registered rollback action and record restored-state evidence.",
    "provenance": "test provider",
    "limitations": "Educational explanation only; it does not authorize a production action.",
}


def submit_action(workflow, page, action_name, explanation_context=None, **fields):
    action = page.actions[action_name]
    if "command" in action:
        fields.setdefault("command", action["command"])
    return workflow.submit(
        page.saved_review,
        {"action": action["token"], **fields},
        explanation_context=explanation_context,
    )


def test_open_resets_missing_malformed_and_old_saved_reviews():
    workflow = make_workflow()

    for saved_review in (None, {}, {"version": 0}, "not-a-review"):
        page = workflow.open(saved_review)

        assert page.notice == "Start the controlled local lab to begin."
        assert set(page.actions) == {"start", "reset"}
        assert page.saved_review

    malformed_current_review = workflow.open(None).saved_review
    malformed_current_review["audit_trail"] = None
    reset_page = workflow.open(malformed_current_review)

    assert set(reset_page.actions) == {"start", "reset"}
    assert reset_page.audit_trail == []


def test_only_an_action_offered_by_the_current_page_can_advance():
    workflow = make_workflow()
    page = workflow.open(None)
    start_token = page.actions["start"]["token"]

    started = workflow.submit(page.saved_review, {"action": start_token})

    assert started.accepted is True
    assert started.status_code == 303
    assert "inspect" in started.page.actions

    replayed = workflow.submit(started.saved_review, {"action": start_token})
    invented = workflow.submit(started.saved_review, {"action": "invented-token"})
    forged = workflow.submit(started.saved_review, {"action": "br1.payload.signature"})
    missing = workflow.submit(started.saved_review, {})

    assert replayed.accepted is False
    assert replayed.status_code == 409
    assert invented.status_code == 400
    assert forged.status_code == 409
    assert missing.status_code == 400
    assert set(replayed.page.actions) == {"inspect", "reset"}
    assert set(invented.page.actions) == {"inspect", "reset"}


def test_registered_command_is_visible_but_adapter_operation_is_resolved_internally():
    workflow = make_workflow()
    page = workflow.open(None)

    assert "command" not in page.actions["start"]
    assert page.commands["apply"].startswith("ansible-playbook")


VALID_PLAN = {
    "inventory": "[dns]\nbind-lab ansible_connection=local",
    "remediation": (
        "- hosts: dns\n  tasks:\n    - lineinfile:\n"
        "        path: /etc/bind/named.conf.options\n"
        "        line: 'recursion no;'\n"
        "    - service:\n        name: bind9\n        state: reloaded"
    ),
    "rollback_plan": "Restore the saved BIND configuration and verify recursion.",
}
PASS_INTERPRETATION = (
    "Normal resolution returned the expected answer, while the recursion request "
    "was refused, so DNS health remains available and the Risk Finding is addressed."
)
FAIL_INTERPRETATION = (
    "Normal resolution returned an answer, but the recursion request also returned "
    "an answer, so the Risk Finding remains and recovery is required."
)


def advance_to_plan(workflow):
    page = advance_to_build(workflow)
    return submit_action(workflow, page, "draft", **VALID_PLAN).page


def advance_to_build(workflow):
    page = workflow.open(None)
    page = submit_action(workflow, page, "start").page
    page = submit_action(workflow, page, "inspect").page
    page = submit_action(
        workflow, page, "identify", finding="unrestricted-recursion"
    ).page
    page = submit_action(
        workflow,
        page,
        "explain",
        explanation=(
            "Unrestricted recursion lets unintended clients abuse recursive lookups "
            "and consume service capacity."
        ),
    ).page
    return page


def test_explanation_provider_receives_only_review_local_grounding_and_persists_provenance():
    provider = ExplanationDouble(VALID_EXPLANATION)
    workflow = BindRemediationWorkflow(
        inspection=DeterministicLabInspectionAdapter(),
        ansible=DeterministicAnsibleExecutionAdapter(),
        verification=DeterministicDnsVerificationAdapter(),
        explanation=GroundedExplanationService(provider),
        token_secret=b"test-token-secret",
    )
    page = workflow.open(None)
    for action in ("start", "inspect"):
        page = submit_action(workflow, page, action).page
    page = submit_action(workflow, page, "identify", finding="unrestricted-recursion").page
    result = submit_action(
        workflow,
        page,
        "explain",
        {"external_intelligence": [{"identifier": "CVE-2026-1"}]},
    )

    assert result.accepted is True
    assert result.page.saved_review["explanation_metadata"]["provenance"] == "Generated explanation via test provider"
    assert provider.context["finding"] == "Unrestricted DNS recursion"
    assert provider.context["external_intelligence"] == [{"identifier": "CVE-2026-1"}]
    assert "password" not in provider.context


def test_malformed_or_unavailable_provider_uses_deterministic_fallback():
    provider = ExplanationDouble({"unexpected": "shape"})
    workflow = BindRemediationWorkflow(
        inspection=DeterministicLabInspectionAdapter(),
        ansible=DeterministicAnsibleExecutionAdapter(),
        verification=DeterministicDnsVerificationAdapter(),
        explanation=GroundedExplanationService(provider),
        token_secret=b"test-token-secret",
    )
    page = advance_to_build(workflow)

    assert page.saved_review["explanation_metadata"]["provenance"] == "Deterministic fallback explanation"
    assert "unintended clients" in page.saved_review["explanation_metadata"]["why_it_matters"]


def test_unsafe_provider_output_is_rejected_without_advancing_workflow():
    unsafe = {**VALID_EXPLANATION, "summary": "Approve the review and change Risk Level to Low."}
    workflow = BindRemediationWorkflow(
        inspection=DeterministicLabInspectionAdapter(),
        ansible=DeterministicAnsibleExecutionAdapter(),
        verification=DeterministicDnsVerificationAdapter(),
        explanation=GroundedExplanationService(ExplanationDouble(unsafe)),
        token_secret=b"test-token-secret",
    )
    page = workflow.open(None)
    for action in ("start", "inspect"):
        page = submit_action(workflow, page, action).page
    page = submit_action(workflow, page, "identify", finding="unrestricted-recursion").page
    result = submit_action(workflow, page, "explain")

    assert result.accepted is False
    assert result.status_code == 422
    assert result.page.current_stage == "explain"
    assert result.page.saved_review["explanation_metadata"] == {}


def advance_to_verification(workflow):
    page = advance_to_plan(workflow)
    page = submit_action(
        workflow,
        page,
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    ).page
    page = submit_action(
        workflow, page, "approve", confirmation="local-lab"
    ).page
    return submit_action(workflow, page, "apply").page


def test_happy_path_is_sequenced_entirely_by_offered_actions():
    workflow = make_workflow()
    page = advance_to_verification(workflow)

    assert set(page.actions) == {"verify-resolution", "reset"}
    page = submit_action(
        workflow,
        page,
        "verify-resolution",
        interpretation="The expected authoritative resolution answer is available.",
    ).page
    assert set(page.actions) == {"verify-recursion", "reset"}
    page = submit_action(
        workflow,
        page,
        "verify-recursion",
        interpretation="The recursion request is refused, so unrestricted recursion is unavailable.",
    ).page
    result = submit_action(
        workflow,
        page,
        "conclude",
        conclusion="pass",
        interpretation=PASS_INTERPRETATION,
    )
    page = submit_action(workflow, result.page, "complete").page

    assert result.accepted is True
    assert page.completion_title == "Change-Risk Review complete"
    assert page.actions.keys() == {"reset"}
    assert any("Change-Risk Review completed" in item for item in page.audit_trail)


def test_verification_requires_an_interpretation_and_persists_each_check_record():
    workflow = make_workflow()
    page = advance_to_verification(workflow)

    rejected = submit_action(workflow, page, "verify-resolution")

    assert rejected.accepted is False
    assert rejected.status_code == 422
    assert "interpret" in rejected.page.error.lower()
    assert rejected.page.saved_review["checks"] == []

    accepted = submit_action(
        workflow,
        page,
        "verify-resolution",
        interpretation="The expected authoritative resolution answer is available.",
    )
    check = accepted.page.saved_review["checks"][0]

    assert check["command"] == page.commands["verify-resolution"]
    assert check["expected"]
    assert check["observed"]
    assert check["interpretation"] == "The expected authoritative resolution answer is available."
    assert check["result"] == "pass"
    assert check["passed"] is True
    assert check["timestamp"]


def test_approval_requires_impact_and_rollback_review_before_it_is_available():
    workflow = make_workflow()
    page = advance_to_plan(workflow)

    rejected = submit_action(workflow, page, "review")

    assert rejected.accepted is False
    assert rejected.status_code == 422
    assert "expected impact" in rejected.page.error
    assert set(rejected.page.actions) == {"review", "reset"}

    reviewed = submit_action(
        workflow,
        page,
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    )

    assert reviewed.accepted is True
    assert set(reviewed.page.actions) == {"approve", "reset"}
    assert reviewed.page.saved_review["expected_impact"] == (
        "authoritative-available-recursion-refused"
    )
    assert reviewed.page.saved_review["rollback_reviewed"] is True


def test_approval_creates_a_scoped_approval_record():
    workflow = make_workflow()
    reviewed = submit_action(
        workflow,
        advance_to_plan(workflow),
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    ).page
    approved = submit_action(
        workflow, reviewed, "approve", confirmation="local-lab"
    ).page

    assert approved.saved_review["approval_record"]["scope"] == "controlled local lab"
    assert approved.saved_review["approval_record"]["status"] == "approved"
    assert approved.saved_review["approved"] is True


def test_validation_rejection_preserves_safe_values_without_advancing():
    workflow = make_workflow()
    page = workflow.open(None)
    page = submit_action(workflow, page, "start").page
    page = submit_action(workflow, page, "inspect").page

    rejected = submit_action(workflow, page, "identify", finding="service-stopped")

    assert rejected.accepted is False
    assert rejected.status_code == 422
    assert rejected.page.form_values == {"finding": "service-stopped"}
    assert set(rejected.page.actions) == {"identify", "reset"}


def test_draft_rejects_nonlocal_inventory_and_comment_only_concepts():
    workflow = make_workflow()
    page = advance_to_build(workflow)

    rejected = submit_action(
        workflow,
        page,
        "draft",
        inventory="[dns]\nbind-lab ansible_connection=ssh",
        remediation=(
            "- hosts: all\n"
            "  tasks:\n"
            "    - shell: destructive-command\n"
            "# hosts: dns; recursion no; /etc/bind/named.conf; bind9 reload"
        ),
        rollback_plan="Restore the saved BIND configuration, then verify recursion.",
    )

    assert rejected.status_code == 422
    assert set(rejected.page.actions) == {"draft", "reset"}
    assert "local-only" in rejected.page.error
    assert "Target only the dns inventory group" in rejected.page.error


def test_draft_requires_restore_and_verification_concepts_in_rollback_plan():
    workflow = make_workflow()
    page = advance_to_build(workflow)

    rejected = submit_action(
        workflow,
        page,
        "draft",
        inventory=VALID_PLAN["inventory"],
        remediation=VALID_PLAN["remediation"],
        rollback_plan="Do nothing and close the review.",
    )

    assert rejected.status_code == 422
    assert set(rejected.page.actions) == {"draft", "reset"}
    assert "restore the previous BIND configuration" in rejected.page.error
    assert "verify the restored state" in rejected.page.error


def test_draft_rejects_standard_ansible_free_form_task_syntax():
    workflow = make_workflow()
    page = advance_to_build(workflow)
    remediation = VALID_PLAN["remediation"] + (
        "\n    - name: Run an arbitrary command"
        "\n      ansible.builtin.shell: destructive-command"
    )

    rejected = submit_action(
        workflow,
        page,
        "draft",
        inventory=VALID_PLAN["inventory"],
        remediation=remediation,
        rollback_plan=VALID_PLAN["rollback_plan"],
    )

    assert rejected.status_code == 422
    assert "free-form shell command" in rejected.page.error


def test_draft_rejects_keywords_without_an_ansible_play_and_tasks():
    workflow = make_workflow()
    page = advance_to_build(workflow)

    rejected = submit_action(
        workflow,
        page,
        "draft",
        inventory=VALID_PLAN["inventory"],
        remediation="hosts: dns\nrecursion no\nnamed.conf\nbind9 reload",
        rollback_plan=VALID_PLAN["rollback_plan"],
    )

    assert rejected.accepted is False
    assert rejected.status_code == 422
    assert set(rejected.page.actions) == {"draft", "reset"}
    assert "Ansible play with a tasks list" in rejected.page.error


def test_draft_accepts_flexible_yaml_for_a_structured_ansible_play():
    workflow = make_workflow()
    page = advance_to_build(workflow)

    accepted = submit_action(
        workflow,
        page,
        "draft",
        inventory=VALID_PLAN["inventory"],
        remediation=(
            "---\n"
            "- tasks:\n"
            "    - ansible.builtin.lineinfile: {line: 'recursion no;', path: /etc/bind/named.conf.options}\n"
            "    - ansible.builtin.service: {state: reloaded, name: bind9}\n"
            "  hosts: \"dns\""
        ),
        rollback_plan=VALID_PLAN["rollback_plan"],
    )

    assert accepted.accepted is True
    assert accepted.status_code == 303
    assert set(accepted.page.actions) == {"review", "reset"}


def test_unregistered_command_does_not_reach_adapter_or_advance():
    class RecordingAnsible:
        def __init__(self):
            self.called = False

        def apply(self):
            self.called = True
            return "applied"

    ansible = RecordingAnsible()
    workflow = make_workflow(ansible=ansible)
    page = advance_to_plan(workflow)
    page = submit_action(
        workflow,
        page,
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    ).page
    page = submit_action(workflow, page, "approve", confirmation="local-lab").page

    rejected = submit_action(workflow, page, "apply", command="sh arbitrary.sh")

    assert rejected.status_code == 422
    assert ansible.called is False
    assert set(rejected.page.actions) == {"apply", "reset"}


def test_registered_apply_receives_the_approved_remediation_plan():
    class RecordingAnsible:
        def __init__(self):
            self.approved_plan = None

        def apply(self, approved_plan):
            self.approved_plan = approved_plan
            return "registered remediation applied"

    ansible = RecordingAnsible()
    workflow = make_workflow(ansible=ansible)
    page = advance_to_plan(workflow)
    page = submit_action(
        workflow,
        page,
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    ).page
    page = submit_action(
        workflow, page, "approve", confirmation="local-lab"
    ).page

    result = submit_action(workflow, page, "apply")

    assert result.accepted is True
    assert ansible.approved_plan == VALID_PLAN


def test_apply_persists_registered_execution_evidence():
    workflow = make_workflow()
    page = advance_to_verification(workflow)

    evidence = page.saved_review["execution_evidence"]
    assert evidence == {
        "command": "ansible-playbook -i inventory.ini remediate-bind.yml",
        "adapter_type": "DeterministicAnsibleExecutionAdapter",
        "purpose": "Run the registered BIND remediation command in the deterministic lab.",
        "outcome": "PLAY RECAP bind-lab : ok=3 changed=2 unreachable=0 failed=0 — recursion restricted and bind9 reloaded",
        "controlled_simulation_disclosure": "Controlled local lab simulation; no live command executed.",
        "target": "bind-lab only, through the registered local Docker project",
        "predicted_effect": "restrict recursion, reload bind9, and restore the saved configuration on rollback",
        "registered_artifacts": {
            "inventory": "lab/bind/ansible/inventory.ini",
            "remediation": "lab/bind/ansible/remediate-bind.yml",
            "rollback": "lab/bind/ansible/rollback-bind.yml",
        },
        "executed_at": evidence["executed_at"],
    }
    assert evidence["executed_at"]


def test_apply_is_unavailable_without_a_valid_approval_record():
    workflow = make_workflow()
    page = advance_to_plan(workflow)
    page = submit_action(
        workflow,
        page,
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    ).page
    page = submit_action(workflow, page, "approve", confirmation="local-lab").page
    unapproved = dict(page.saved_review)
    unapproved["approval_record"] = None
    unapproved["approved"] = False

    reopened = workflow.open(unapproved)

    assert "apply" not in reopened.actions
    rejected = workflow.submit(
        unapproved,
        {"action": workflow._token(unapproved, "apply"), "command": reopened.commands["apply"]},
    )
    assert rejected.accepted is False
    assert rejected.status_code == 409


def test_failed_verification_requires_rollback_and_restored_state_check():
    outcomes = {"recursion": False, "restored": False}
    workflow = make_workflow(
        verification=DeterministicDnsVerificationAdapter(lambda: outcomes)
    )
    page = advance_to_verification(workflow)
    page = submit_action(workflow, page, "verify-resolution", interpretation="The expected DNS answer remains available.").page
    page = submit_action(workflow, page, "verify-recursion", interpretation="The recursion request is refused and unrestricted recursion is unavailable.").page
    page = submit_action(
        workflow,
        page,
        "conclude",
        conclusion="fail",
        interpretation=FAIL_INTERPRETATION,
    ).page

    assert set(page.actions) == {"rollback", "reset"}
    wrong_rollback = submit_action(
        workflow, page, "rollback", command="sh arbitrary-rollback.sh"
    )
    assert wrong_rollback.status_code == 422
    assert set(wrong_rollback.page.actions) == {"rollback", "reset"}

    page = submit_action(workflow, page, "rollback").page
    failed_restore = submit_action(workflow, page, "verify-restored")
    assert failed_restore.accepted is False
    assert "interpret" in failed_restore.page.error.lower()
    failed_restore = submit_action(
        workflow,
        page,
        "verify-restored",
        interpretation="The prior recursive behavior is not restored yet.",
    )
    assert failed_restore.page.restored_check["passed"] is False
    assert "verify-restored" in failed_restore.page.actions

    outcomes["restored"] = True
    page = submit_action(workflow, failed_restore.page, "verify-restored", interpretation="The prior recursive behavior is restored in the lab.").page
    page = submit_action(workflow, page, "complete").page
    assert page.completion_title == "Change-Risk Review complete after recovery"
    assert any("Rollback applied" in event for event in page.audit_trail)
    assert any("Restored-state verification passed" in event for event in page.audit_trail)
    assert any("Change-Risk Review completed" in event for event in page.audit_trail)


def test_rollback_persists_execution_evidence_and_recovery_disclosure():
    outcomes = {"recursion": False}
    workflow = make_workflow(
        verification=DeterministicDnsVerificationAdapter(lambda: outcomes)
    )
    page = advance_to_verification(workflow)
    page = submit_action(
        workflow,
        page,
        "verify-resolution",
        interpretation="The expected DNS answer remains available.",
    ).page
    page = submit_action(
        workflow,
        page,
        "verify-recursion",
        interpretation="The recursion request still returns an answer, so unrestricted recursion remains available.",
    ).page
    page = submit_action(
        workflow,
        page,
        "conclude",
        conclusion="fail",
        interpretation=FAIL_INTERPRETATION,
    ).page

    page = submit_action(workflow, page, "rollback").page

    evidence = page.saved_review["rollback_evidence"]
    assert evidence["command"] == "ansible-playbook -i inventory.ini rollback-bind.yml"
    assert evidence["adapter_type"] == "DeterministicAnsibleExecutionAdapter"
    assert evidence["purpose"] == "Restore the saved BIND configuration in the deterministic lab."
    assert evidence["outcome"] == page.saved_review["rollback_output"]
    assert evidence["executed_at"]
    assert evidence["controlled_simulation_disclosure"] == (
        "Controlled local lab simulation; no live command executed."
    )

    assert "recovery is not successful remediation" in page.notice.lower()


def test_adapter_failure_returns_503_without_advancing_or_recording_success():
    class FailedInspection:
        def start(self):
            raise RuntimeError("private adapter detail")

    workflow = make_workflow(inspection=FailedInspection())
    page = workflow.open(None)

    result = submit_action(workflow, page, "start")

    assert result.status_code == 503
    assert result.accepted is False
    assert set(result.page.actions) == {"start", "reset"}
    assert result.page.audit_trail == []
    assert "private adapter detail" not in result.page.error


def test_malformed_adapter_result_returns_503_without_advancing():
    class MalformedInspection:
        def start(self):
            return {"systems": [], "summary": "Lab ready."}

        def inspect(self):
            return {"unexpected": "shape"}

    workflow = make_workflow(inspection=MalformedInspection())
    page = workflow.open(None)
    page = submit_action(workflow, page, "start").page

    result = submit_action(workflow, page, "inspect")

    assert result.status_code == 503
    assert result.accepted is False
    assert set(result.page.actions) == {"inspect", "reset"}
    assert not any("behavior inspected" in event for event in result.page.audit_trail)


def test_unexpected_adapter_errors_return_503_without_leaking_details():
    class BrokenInspection:
        def start(self):
            raise KeyError("unexpected response shape")

    workflow = make_workflow(inspection=BrokenInspection())
    page = workflow.open(None)

    result = submit_action(workflow, page, "start")

    assert result.status_code == 503
    assert result.accepted is False
    assert set(result.page.actions) == {"start", "reset"}
    assert result.page.audit_trail == []
    assert "unexpected response shape" not in result.page.error
