"""The only BIND Ansible artifacts that the local workflow may execute."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RegisteredBindArtifacts:
    inventory: str
    remediation: str
    rollback: str
    target: str
    effect: str


REGISTERED_BIND_ARTIFACTS = RegisteredBindArtifacts(
    inventory="lab/bind/ansible/inventory.ini",
    remediation="lab/bind/ansible/remediate-bind.yml",
    rollback="lab/bind/ansible/rollback-bind.yml",
    target="bind-lab only, through the registered local Docker project",
    effect="restrict recursion, reload bind9, and restore the saved configuration on rollback",
)


def is_registered_execution_plan(plan):
    """Tell adapters whether a workflow plan is bound to this artifact set."""

    return isinstance(plan, dict) and plan.get("registered_artifacts") == {
        "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
        "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
        "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
    }
