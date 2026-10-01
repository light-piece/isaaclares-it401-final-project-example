import pytest

from app import create_app


APPLY_COMMAND = "ansible-playbook -i inventory.ini remediate-bind.yml"
ROLLBACK_COMMAND = "ansible-playbook -i inventory.ini rollback-bind.yml"
RESOLUTION_COMMAND = "dig @bind-lab training.example A"
RECURSION_COMMAND = "dig @bind-lab example.org A +recurse"
RESTORE_COMMAND = "dig @bind-lab example.org A +recurse"
PASS_INTERPRETATION = (
    "Normal resolution returned the expected answer, while the recursion request "
    "was refused, so DNS health remains available and the Risk Finding is addressed."
)
FAIL_INTERPRETATION = (
    "Normal resolution returned an answer, but the recursion request also returned "
    "an answer, so the Risk Finding remains and recovery is required."
)


@pytest.fixture
def client():
    app = create_app("development")
    app.config.update(TESTING=True, SECRET_KEY="bind-workflow-test")
    with app.test_client() as client:
        yield client


def post_action(client, action, **values):
    return client.post(
        "/bind-remediation/actions",
        data={"action": action, **values},
        follow_redirects=True,
    )


def advance_to_valid_draft(client):
    post_action(client, "start")
    post_action(client, "inspect")
    post_action(client, "identify", finding="unrestricted-recursion")
    post_action(
        client,
        "explain",
        explanation=(
            "Unrestricted recursion lets unintended clients abuse the DNS server "
            "for recursive lookups and can consume service capacity."
        ),
    )
    return post_action(
        client,
        "draft",
        inventory="[dns]\nbind-lab ansible_connection=local",
        remediation=(
            "- hosts: dns\n"
            "  tasks:\n"
            "    - lineinfile:\n"
            "        path: /etc/bind/named.conf.options\n"
            "        line: 'recursion no;'\n"
            "    - service:\n"
            "        name: bind9\n"
            "        state: reloaded"
        ),
        rollback_plan=(
            "Run the registered rollback playbook to restore the saved BIND "
            "configuration, then verify recursive lookup behavior."
        ),
    )


def test_operator_can_complete_guided_bind_remediation(client):
    response = client.get("/bind-remediation")
    assert response.status_code == 200
    assert b"Guided BIND Remediation" in response.data
    assert b"controlled local lab" in response.data
    assert b"not a production approval system" in response.data

    response = advance_to_valid_draft(client)
    assert b"Remediation Plan ready for impact review" in response.data
    assert b"unrestricted recursion" in response.data
    assert b"ISC BIND 9 Configuration Reference" in response.data
    assert b"ISC BIND Best Practices" in response.data
    assert b"Source fact" in response.data
    assert b"Local-system fact" in response.data
    assert b"BIND configuration" in response.data
    assert b"DNS client observation" in response.data

    post_action(client, "review")
    post_action(client, "approve", confirmation="local-lab")
    response = post_action(client, "apply", command=APPLY_COMMAND)
    assert APPLY_COMMAND.encode() in response.data
    assert b"registered remediation completed" in response.data

    response = post_action(
        client, "verify-resolution", command=RESOLUTION_COMMAND
    )
    assert b"192.0.2.53" in response.data
    response = post_action(client, "verify-recursion", command=RECURSION_COMMAND)
    assert b"recursion requested but not available" in response.data

    response = post_action(client, "conclude", conclusion="pass")
    assert response.status_code == 422
    assert b"Interpret both the normal resolution evidence" in response.data

    response = post_action(
        client,
        "conclude",
        conclusion="pass",
        interpretation=PASS_INTERPRETATION,
    )
    assert b"ready to complete" in response.data
    response = post_action(client, "complete")
    assert b"Change-Risk Review complete" in response.data
    assert b"Resolution check passed" in response.data
    assert b"Recursion check passed" in response.data
    assert b"Local lab remediation approved" in response.data


def test_guards_explain_unavailable_actions_and_invalid_drafts(client):
    response = post_action(client, "apply", command=APPLY_COMMAND)
    assert response.status_code == 409
    assert b"Approve the reviewed local remediation before applying it" in response.data

    response = post_action(client, "verify-resolution", command=RESOLUTION_COMMAND)
    assert response.status_code == 409
    assert b"Apply the registered remediation before verification" in response.data

    post_action(client, "start")
    post_action(client, "inspect")
    post_action(client, "identify", finding="unrestricted-recursion")
    post_action(
        client,
        "explain",
        explanation="Unintended clients can abuse unrestricted recursive lookups.",
    )
    response = post_action(
        client,
        "draft",
        inventory="localhost",
        remediation="change the config",
        rollback_plan="",
    )
    assert response.status_code == 422
    assert b"inventory group named dns" in response.data
    assert b"recursion no" in response.data
    assert b"Rollback Plan" in response.data


def test_unregistered_commands_do_not_advance_the_workflow(client):
    advance_to_valid_draft(client)
    post_action(client, "review")
    post_action(client, "approve", confirmation="local-lab")

    response = post_action(client, "apply", command="sh arbitrary-script.sh")
    assert response.status_code == 422
    assert b"Select the registered apply command" in response.data
    assert b"Remediation not applied" in response.data


def test_failed_verification_requires_registered_rollback_and_restore_check(client):
    app = client.application
    app.config["BIND_VERIFICATION_OUTCOMES"] = {"recursion": False}

    advance_to_valid_draft(client)
    post_action(client, "review")
    post_action(client, "approve", confirmation="local-lab")
    post_action(client, "apply", command=APPLY_COMMAND)
    post_action(client, "verify-resolution", command=RESOLUTION_COMMAND)
    response = post_action(client, "verify-recursion", command=RECURSION_COMMAND)
    assert b"flags: qr rd ra" in response.data

    response = post_action(
        client,
        "conclude",
        conclusion="fail",
        interpretation=FAIL_INTERPRETATION,
    )
    assert b"Rollback is required" in response.data
    response = post_action(client, "complete")
    assert response.status_code == 409
    assert b"cannot complete until rollback" in response.data

    response = post_action(client, "rollback", command="ansible-playbook unsafe.yml")
    assert response.status_code == 422
    assert b"Select the registered rollback command" in response.data

    class FailedRollbackAdapter:
        def rollback(self):
            raise RuntimeError("simulated rollback failure")

    workflow = app.extensions["bind_remediation_workflow"]
    working_ansible = workflow.ansible
    workflow.ansible = FailedRollbackAdapter()
    response = post_action(client, "rollback", command=ROLLBACK_COMMAND)
    assert response.status_code == 503
    assert b"workflow adapter could not complete" in response.data
    assert b"simulated rollback failure" not in response.data

    workflow.ansible = working_ansible
    response = post_action(client, "rollback", command=ROLLBACK_COMMAND)
    assert b"registered rollback completed" in response.data

    app.config["BIND_VERIFICATION_OUTCOMES"] = {"restored": False}
    response = post_action(client, "verify-restored", command=RESTORE_COMMAND)
    assert b"Restored-state verification failed" in response.data
    assert b"Verify restored state" in response.data

    app.config["BIND_VERIFICATION_OUTCOMES"] = {"restored": True}
    response = post_action(client, "verify-restored", command=RESTORE_COMMAND)
    assert b"previous recursive behavior is restored" in response.data
    response = post_action(client, "complete")
    assert b"Change-Risk Review complete after recovery" in response.data
    assert b"Rollback applied" in response.data
    assert b"Restored-state verification passed" in response.data


def test_existing_it_change_risk_level_is_unchanged(client):
    before = client.get("/explore")
    advance_to_valid_draft(client)
    post_action(client, "review")
    post_action(client, "approve", confirmation="local-lab")
    post_action(client, "apply", command=APPLY_COMMAND)
    after = client.get("/explore")

    assert before.data.count(b"High Risk") == after.data.count(b"High Risk")
    assert b"manually assigned" in client.get("/bind-remediation").data


def test_adapter_failure_is_an_understandable_state_and_does_not_advance(client):
    class UnavailableInspectionAdapter:
        def start(self):
            raise RuntimeError("docker socket unavailable")

    workflow = client.application.extensions["bind_remediation_workflow"]
    workflow.inspection = UnavailableInspectionAdapter()

    response = post_action(client, "start")

    assert response.status_code == 503
    assert b"workflow adapter could not complete" in response.data
    assert b"Start controlled local lab" in response.data
    assert b"docker socket unavailable" not in response.data


def test_apply_and_verification_adapter_failures_do_not_advance(client):
    class UnavailableAnsibleAdapter:
        def apply(self):
            raise RuntimeError("ansible unavailable")

    class UnavailableVerificationAdapter:
        def verify_resolution(self):
            raise RuntimeError("dns client unavailable")

    advance_to_valid_draft(client)
    post_action(client, "review")
    post_action(client, "approve", confirmation="local-lab")
    workflow = client.application.extensions["bind_remediation_workflow"]
    working_ansible = workflow.ansible
    workflow.ansible = UnavailableAnsibleAdapter()

    response = post_action(client, "apply", command=APPLY_COMMAND)
    assert response.status_code == 503
    assert b"workflow adapter could not complete" in response.data
    assert b"ansible unavailable" not in response.data
    assert b"Remediation not applied" in response.data

    workflow.ansible = working_ansible
    post_action(client, "apply", command=APPLY_COMMAND)
    workflow.verification = UnavailableVerificationAdapter()
    response = post_action(client, "verify-resolution", command=RESOLUTION_COMMAND)
    assert response.status_code == 503
    assert b"workflow adapter could not complete" in response.data
    assert b"dns client unavailable" not in response.data
    assert b"Run normal DNS resolution check" in response.data
