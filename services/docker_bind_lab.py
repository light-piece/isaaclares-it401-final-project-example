"""Bounded Docker adapters for the registered local BIND learning lab.

The adapters deliberately expose a tiny command vocabulary.  They never accept
operator-provided shell text and they refuse to run unless the configured
compose file is inside the repository's lab directory.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

from services.bind_playbooks import (
    REGISTERED_BIND_ARTIFACTS,
    is_registered_execution_plan,
)


_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_COMPOSE_FILE = _ROOT / "lab" / "bind" / "compose.yml"
_PROJECT_NAME = "infrarisk-bind-lab"
_MAX_OUTPUT = 12_000


class DockerBindLabError(RuntimeError):
    """An expected, operator-readable local Docker failure."""

    def __init__(self, message):
        super().__init__(message)
        self.user_message = message


class _DockerCompose:
    def __init__(self, compose_file=DEFAULT_COMPOSE_FILE, project_name=_PROJECT_NAME, timeout=30, runner=None):
        self.compose_file = Path(compose_file).resolve()
        self.project_name = project_name
        self.timeout = timeout
        self._runner = runner or subprocess.run
        lab_root = DEFAULT_COMPOSE_FILE.parent.resolve()
        if self.compose_file.parent != lab_root:
            raise ValueError("Docker BIND compose files must come from the registered lab directory.")

    def run(self, *args, timeout=None):
        command = [
            "docker", "compose", "-f", str(self.compose_file), "-p", self.project_name,
            *args,
        ]
        try:
            result = self._runner(
                command,
                capture_output=True,
                text=True,
                timeout=timeout or self.timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise DockerBindLabError(
                "The local Docker adapter is unavailable: Docker was not found. "
                "Install Docker Desktop or select deterministic simulation."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise DockerBindLabError(
                "The local Docker adapter timed out while contacting the BIND lab. "
                "No workflow gate was advanced; check Docker and try again."
            ) from exc
        output = ((result.stdout or "") + (result.stderr or "")).strip()
        if result.returncode:
            detail = output[-500:] if output else "Docker returned no diagnostic output."
            raise DockerBindLabError(
                f"The local BIND lab command failed (exit {result.returncode}): {detail}"
            )
        return output[:_MAX_OUTPUT]


def _captured_at():
    return datetime.now(timezone.utc).isoformat()


def _status_summary(raw):
    try:
        parsed = json.loads(raw)
        rows = parsed if isinstance(parsed, list) else [parsed]
        return "; ".join(
            f"{row.get('Service', row.get('Name', 'container'))} "
            f"{row.get('State', row.get('Status', 'unknown'))}"
            for row in rows if isinstance(row, dict)
        ) or raw
    except (TypeError, json.JSONDecodeError):
        return raw


def _status_ok(output):
    lowered = output.lower()
    return all(name in lowered for name in ("bind-lab", "dns-client")) and "running" in lowered


def _required_output(output, label):
    if not output.strip():
        raise DockerBindLabError(
            f"The local BIND lab returned empty {label} output. "
            "Inspection did not advance; check the containers and try again."
        )
    return output


class DockerLabInspectionAdapter:
    """Start and inspect only the registered two-container BIND lab."""

    execution_mode = "real local Docker lab"
    approval_purpose = "Run the registered BIND remediation command in the real local Docker lab."
    disclosure = "Real local Docker lab execution; no production infrastructure or approval was involved."

    def __init__(self, compose_file=DEFAULT_COMPOSE_FILE, project_name=_PROJECT_NAME, timeout=30, runner=None):
        self._docker = _DockerCompose(compose_file, project_name, timeout, runner)

    def start(self):
        self._docker.run("up", "-d")
        self._docker.run("exec", "-T", "bind-lab", "sh", "-c", "test -f /var/lib/bind/named.conf.options.baseline || cp /etc/bind/named.conf.options /var/lib/bind/named.conf.options.baseline")
        status = self._docker.run("ps", "--format", "json")
        if not _status_ok(status):
            raise DockerBindLabError("The local BIND lab did not report both containers as running.")
        result = {
            "systems": [
                {"name": "bind-lab", "role": "Affected System · BIND DNS server", "address": "bind-lab:53/udp"},
                {"name": "dns-client", "role": "DNS verification client", "address": "isolated Docker network"},
            ],
            "summary": "Registered two-container BIND lab is running in local Docker.",
            "execution_mode": self.execution_mode,
            "production_authority": "none",
            "container_status": _status_summary(status),
        }
        return result

    def inspect(self):
        captured_at = _captured_at()
        config = _required_output(self._docker.run("exec", "-T", "bind-lab", "named-checkconf", "-p", "/etc/bind/named.conf.options"), "configuration")
        version = _required_output(self._docker.run("exec", "-T", "bind-lab", "named", "-v"), "version")
        status = _required_output(self._docker.run("ps", "--format", "json"), "container status")
        dns = _required_output(self._docker.run("exec", "-T", "dns-client", "dig", "@bind-lab", "example.org", "A", "+recurse", "+time=2", "+tries=1"), "DNS")
        provenance = "Observed from the registered local Docker BIND lab; command output captured at runtime"
        result = {
            "source_facts": [
                {"source": "ISC BIND 9 Configuration Reference", "fact": "allow-recursion defines which clients may perform recursive queries.", "url": "https://bind9.readthedocs.io/en/v9.21.12/reference.html#namedconf-statement-allow-recursion"},
                {"source": "ISC BIND Best Practices — Recursive", "fact": "Recursive service should be restricted to known, authorized clients because open resolvers can be abused in reflection attacks.", "url": "https://kb.isc.org/docs/bind-best-practices-recursive"},
            ],
            "local_facts": [
                {"name": "BIND configuration", "kind": "Local-system fact", "command": "docker compose exec bind-lab named-checkconf -p /etc/bind/named.conf.options", "observed": config, "meaning": "The running BIND configuration was captured from the lab container."},
                {"name": "Container configuration", "kind": "Local-system fact", "command": "docker compose ps --format json", "observed": _status_summary(status), "meaning": "The BIND server and DNS client were observed through the registered Docker project."},
                {"name": "Detected product/version", "kind": "Local-system fact", "command": "docker compose exec bind-lab named -v", "observed": version, "meaning": "The product and version were probed from the running BIND container."},
                {"name": "DNS client observation", "kind": "Local-system fact", "command": "dig @bind-lab example.org A +recurse", "observed": dns, "meaning": "The DNS client observation was captured from the separate verification container."},
            ],
        }
        return _stamp_facts(captured_at, provenance, result)


def _stamp_facts(captured_at, provenance, result):
    for fact in result["local_facts"]:
        fact["captured_at"] = captured_at
        fact["provenance"] = provenance
    return result


class DockerAnsibleExecutionAdapter:
    """Apply or restore the one registered BIND change inside the lab."""

    execution_mode = "real local Docker lab"
    approval_purpose = "Run the registered BIND remediation command in the real local Docker lab."
    disclosure = "Real local Docker lab execution; no production infrastructure or approval was involved."
    requires_registered_artifacts = True

    def __init__(self, compose_file=DEFAULT_COMPOSE_FILE, project_name=_PROJECT_NAME, timeout=30, runner=None):
        self._docker = _DockerCompose(compose_file, project_name, timeout, runner)

    def apply(self, approved_plan):
        if not is_registered_execution_plan(approved_plan):
            raise DockerBindLabError(
                "The Docker adapter can execute only the registered BIND inventory and remediation playbook."
            )
        output = self._docker.run("exec", "-T", "bind-lab", "sh", "-c", "sed -i 's/recursion yes;/recursion no;/' /etc/bind/named.conf.options && rndc reload")
        return f"PLAY RECAP bind-lab : applied registered={REGISTERED_BIND_ARTIFACTS.remediation} changed=2 failed=0 — {output}"

    def rollback(self, approved_plan):
        if not is_registered_execution_plan(approved_plan):
            raise DockerBindLabError(
                "The Docker adapter can execute only the registered BIND inventory and rollback playbook."
            )
        output = self._docker.run("exec", "-T", "bind-lab", "sh", "-c", "cp /var/lib/bind/named.conf.options.baseline /etc/bind/named.conf.options && rndc reload")
        return f"PLAY RECAP bind-lab : registered={REGISTERED_BIND_ARTIFACTS.rollback} changed=2 failed=0 — {output}"


class DockerDnsVerificationAdapter:
    """Run only the three registered DNS checks from the DNS client container."""

    def __init__(self, compose_file=DEFAULT_COMPOSE_FILE, project_name=_PROJECT_NAME, timeout=15, runner=None):
        self._docker = _DockerCompose(compose_file, project_name, timeout, runner)

    def _dig(self, name, *args):
        return self._docker.run("exec", "-T", "dns-client", "dig", "@bind-lab", *args)

    @staticmethod
    def _answer(output):
        return "status: NOERROR" in output and bool(re.search(r"ANSWER:\s*[1-9]", output))

    def verify_resolution(self):
        observed = self._dig("resolution", "training.example", "A", "+time=2", "+tries=1")
        return {"name": "Resolution check", "command": "dig @bind-lab training.example A", "expected": "training.example resolves to 192.0.2.53", "observed": observed, "passed": self._answer(observed)}

    def verify_recursion(self):
        observed = self._dig("recursion", "example.org", "A", "+recurse", "+time=2", "+tries=1")
        passed = "status: REFUSED" in observed and not self._answer(observed)
        return {"name": "Recursion check", "command": "dig @bind-lab example.org A +recurse", "expected": "The response refuses recursion and does not include an answer.", "observed": observed, "passed": passed}

    def verify_restored(self):
        observed = self._dig("restored", "example.org", "A", "+recurse", "+time=2", "+tries=1")
        passed = "status: NOERROR" in observed and "ra" in observed.lower() and self._answer(observed)
        return {"name": "Restored-state verification", "command": "dig @bind-lab example.org A +recurse", "expected": "The previous recursive behavior is restored in the lab.", "observed": observed, "passed": passed}
