import re

import pytest

from app import create_app
from services.bind_remediation_workflow import (
    BindRemediationWorkflow,
    DeterministicAnsibleExecutionAdapter,
    DeterministicDnsVerificationAdapter,
    DeterministicLabInspectionAdapter,
)


PASS_INTERPRETATION = (
    "Normal resolution returned the expected answer, while the recursion request "
    "was refused, so DNS health remains available and the Risk Finding is addressed."
)
VALID_PLAN = {
    "inventory": "[dns]\nbind-lab ansible_connection=local",
    "remediation": (
        "- hosts: dns\n  tasks:\n    - lineinfile:\n"
        "        path: /etc/bind/named.conf.options\n"
        "        line: 'recursion no;'\n"
        "    - service:\n        name: bind9\n        state: reloaded"
    ),
    "rollback_plan": (
        "Run the registered rollback playbook to restore the saved BIND "
        "configuration, then verify recursive lookup behavior."
    ),
}


@pytest.fixture
def client():
    app = create_app("testing")
    app.config.update(TESTING=True, SECRET_KEY="bind-workflow-test")
    with app.test_client() as test_client:
        yield test_client


def current_page(client):
    workflow = client.application.extensions["bind_remediation_workflow"]
    with client.session_transaction() as browser_session:
        return workflow.open(browser_session.get("bind_remediation"))


def post_action(client, action_name, **fields):
    action = current_page(client).actions[action_name]
    if "command" in action:
        fields.setdefault("command", action["command"])
    response = client.post(
        "/bind-remediation/actions",
        data={"action": action["token"], **fields},
        follow_redirects=True,
    )
    # The current action must stay in the open task as prior context collapses.
    active_tasks = re.findall(
        rb'<section class="[^"]*bind-active-step"[^>]*>(.*?)</section>',
        response.data,
        re.S,
    )
    assert len(active_tasks) == 1
    for name, available in current_page(client).actions.items():
        if name != "reset":
            assert available["token"].encode() in active_tasks[0], name
    return response


def advance_to_valid_plan(client):
    client.get("/bind-remediation")
    post_action(client, "start")
    post_action(client, "inspect")
    post_action(client, "identify", finding="unrestricted-recursion")
    post_action(
        client,
        "explain",
        explanation=(
            "Unrestricted recursion lets unintended clients abuse the DNS server "
            "for recursive lookups and consume service capacity."
        ),
    )
    return post_action(client, "draft", **VALID_PLAN)


def test_page_renders_only_temporary_action_tokens_and_safety_disclosures(client):
    response = client.get("/bind-remediation")

    assert response.status_code == 200
    assert b"Guided BIND Remediation" in response.data
    assert b"not a production approval system" in response.data
    assert b"manually assigned Risk Level" in response.data
    assert b'value="start"' not in response.data
    assert re.search(rb'name="action" value="br1\.[^"]+"', response.data)


def test_session_round_trip_and_successful_review_rendering(client):
    change_board_before = client.get("/explore").data
    response = advance_to_valid_plan(client)
    assert b"Remediation Plan ready for impact review" in response.data
    assert b"ISC BIND 9 Configuration Reference" in response.data

    post_action(
        client,
        "review",
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    )
    post_action(client, "approve", confirmation="local-lab")
    response = post_action(client, "apply")
    assert b"registered remediation completed" in response.data
    assert b"ansible-playbook -i inventory.ini remediate-bind.yml" in response.data

    post_action(client, "verify-resolution", interpretation="The expected DNS answer remains available.")
    post_action(client, "verify-recursion", interpretation="The recursion request is refused and unrestricted recursion is unavailable.")
    response = post_action(
        client, "conclude", conclusion="pass", interpretation=PASS_INTERPRETATION
    )
    assert b"ready to complete" in response.data
    response = post_action(client, "complete")
    assert b"Change-Risk Review complete" in response.data
    assert b"Resolution check passed" in response.data
    assert b"Recursion check passed" in response.data

    change_board_after = client.get("/explore").data
    assert change_board_after == change_board_before


def test_http_status_and_safe_form_value_preservation(client):
    client.get("/bind-remediation")
    response = client.post("/bind-remediation/actions", data={})
    assert response.status_code == 400

    response = client.post(
        "/bind-remediation/actions", data={"action": "br1.stale.signature"}
    )
    assert response.status_code == 409

    post_action(client, "start")
    post_action(client, "inspect")
    response = post_action(client, "identify", finding="service-stopped")
    assert response.status_code == 422
    assert b'value="service-stopped" selected' in response.data
    assert b"Compare the recursion setting" in response.data


def test_old_dictionary_session_safely_resets(client):
    with client.session_transaction() as browser_session:
        browser_session["bind_remediation"] = {"stage": "apply", "approved": True}

    response = client.get("/bind-remediation")

    assert response.status_code == 200
    assert b"Start controlled local lab" in response.data
    assert b"Run registered remediation" not in response.data
