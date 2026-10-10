from types import SimpleNamespace

import pytest

from services.bind_playbooks import REGISTERED_BIND_ARTIFACTS

from services.docker_bind_lab import (
    DEFAULT_COMPOSE_FILE,
    DockerAnsibleExecutionAdapter,
    DockerBindLabError,
    DockerDnsVerificationAdapter,
    DockerLabInspectionAdapter,
)


COMPOSE = str(DEFAULT_COMPOSE_FILE)


class DockerRunner:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        key = tuple(command[command.index("-p") + 2:])
        response = self.responses.get(key, "ok")
        if isinstance(response, Exception):
            raise response
        return SimpleNamespace(returncode=0, stdout=response, stderr="")


def test_start_selects_registered_two_container_lab_and_records_real_mode():
    runner = DockerRunner({
        ("up", "-d"): "created",
        ("exec", "-T", "bind-lab", "sh", "-c", "test -f /var/lib/bind/named.conf.options.baseline || cp /etc/bind/named.conf.options /var/lib/bind/named.conf.options.baseline"): "",
        ("ps", "--format", "json"): '[{"Service":"bind-lab","State":"running"},{"Service":"dns-client","State":"running"}]',
    })
    adapter = DockerLabInspectionAdapter(compose_file=COMPOSE, runner=runner)

    lab = adapter.start()

    assert {system["name"] for system in lab["systems"]} == {"bind-lab", "dns-client"}
    assert lab["execution_mode"] == "real local Docker lab"
    assert lab["production_authority"] == "none"
    assert runner.calls[0][0][-2:] == ["up", "-d"]


def test_inspection_returns_four_runtime_evidence_artifacts_with_provenance():
    runner = DockerRunner({
        ("exec", "-T", "bind-lab", "named-checkconf", "-p", "/etc/bind/named.conf.options"): "options { recursion yes; allow-recursion { any; }; };",
        ("exec", "-T", "bind-lab", "named", "-v"): "BIND 9.18.24",
        ("ps", "--format", "json"): '[{"Service":"bind-lab","State":"running"}]',
        ("exec", "-T", "dns-client", "dig", "@bind-lab", "example.org", "A", "+recurse", "+time=2", "+tries=1"): "status: NOERROR; ANSWER: 1",
    })
    result = DockerLabInspectionAdapter(compose_file=COMPOSE, runner=runner).inspect()

    assert {fact["name"] for fact in result["local_facts"]} == {
        "BIND configuration", "Container configuration", "Detected product/version", "DNS client observation",
    }
    assert all("local Docker BIND lab" in fact["provenance"] for fact in result["local_facts"])
    assert all(fact["captured_at"].endswith("+00:00") for fact in result["local_facts"])


def test_dns_adapter_exposes_only_registered_checks_and_interprets_observed_output():
    runner = DockerRunner({
        ("exec", "-T", "dns-client", "dig", "@bind-lab", "training.example", "A", "+time=2", "+tries=1"): "status: NOERROR; ANSWER: 1",
        ("exec", "-T", "dns-client", "dig", "@bind-lab", "example.org", "A", "+recurse", "+time=2", "+tries=1"): "status: REFUSED; ANSWER: 0",
    })
    adapter = DockerDnsVerificationAdapter(compose_file=COMPOSE, runner=runner)

    assert adapter.verify_resolution()["passed"] is True
    assert adapter.verify_recursion()["passed"] is True
    assert {host for call, _ in runner.calls for host in ("training.example", "example.org") if host in call} == {"training.example", "example.org"}


def test_docker_execution_is_bounded_to_registered_container_operations():
    runner = DockerRunner({
        ("exec", "-T", "bind-lab", "sh", "-c", "sed -i 's/recursion yes;/recursion no;/' /etc/bind/named.conf.options && rndc reload"): "reloaded",
        ("exec", "-T", "bind-lab", "sh", "-c", "cp /var/lib/bind/named.conf.options.baseline /etc/bind/named.conf.options && rndc reload"): "restored",
    })
    adapter = DockerAnsibleExecutionAdapter(compose_file=COMPOSE, runner=runner)

    plan = {
        "registered_artifacts": {
            "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
            "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
            "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
        }
    }
    assert "applied" in adapter.apply(plan)
    assert "restored" in adapter.rollback(plan)
    assert all("bind-lab" in call[0] for call in runner.calls)


def test_docker_execution_rejects_unregistered_artifacts_before_touching_lab():
    runner = DockerRunner()
    adapter = DockerAnsibleExecutionAdapter(compose_file=COMPOSE, runner=runner)

    with pytest.raises(DockerBindLabError, match="only the registered BIND"):
        adapter.apply({"remediation": "generated.yml"})
    with pytest.raises(DockerBindLabError, match="only the registered BIND"):
        adapter.rollback({"rollback": "unsafe.yml"})

    assert runner.calls == []


def test_docker_failure_is_operator_readable():
    runner = DockerRunner({("up", "-d"): "daemon down"})
    runner.responses[('ps', '--format', 'json')] = "bind-lab running"
    with pytest.raises(DockerBindLabError, match="did not report both containers"):
        DockerLabInspectionAdapter(compose_file=COMPOSE, runner=runner).start()

    runner = DockerRunner({("up", "-d"): FileNotFoundError()})
    with pytest.raises(DockerBindLabError, match="Docker was not found"):
        DockerLabInspectionAdapter(compose_file=COMPOSE, runner=runner).start()


def test_application_can_register_docker_mode_without_running_docker():
    from app import create_app

    app = create_app("testing", {"BIND_ADAPTER_MODE": "local-docker"})

    assert isinstance(app.extensions["bind_remediation_workflow"]._inspection, DockerLabInspectionAdapter)


def test_workflow_preserves_docker_failure_message_without_a_traceback():
    from services.bind_remediation_workflow import BindRemediationWorkflow

    class FailingInspection:
        def start(self):
            raise DockerBindLabError("Docker daemon is stopped; start Docker Desktop and retry.")

    workflow = BindRemediationWorkflow(FailingInspection(), object(), object(), token_secret=b"test")
    page = workflow.open(None)
    result = workflow.submit(page.saved_review, {"action": page.actions["start"]["token"]})

    assert result.status_code == 503
    assert result.page.error == "Docker daemon is stopped; start Docker Desktop and retry."
    assert result.page.saved_review["phase"] == "setup"
