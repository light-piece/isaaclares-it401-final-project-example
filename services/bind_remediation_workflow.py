import base64
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import secrets
import shlex

import yaml

from services.bind_playbooks import REGISTERED_BIND_ARTIFACTS
from services.explanation_service import GroundedExplanationService, UnsafeExplanationError


_STATE_VERSION = 5
_APPLY_COMMAND = "ansible-playbook -i inventory.ini remediate-bind.yml"
_ROLLBACK_COMMAND = "ansible-playbook -i inventory.ini rollback-bind.yml"
_RESOLUTION_COMMAND = "dig @bind-lab training.example A"
_RECURSION_COMMAND = "dig @bind-lab example.org A +recurse"
_RESTORE_COMMAND = _RECURSION_COMMAND


class DeterministicLabInspectionAdapter:
    def start(self):
        return {"systems": [
            {"name": "bind-lab", "role": "Affected System · BIND DNS server", "address": "172.28.0.2:53/udp"},
            {"name": "dns-client", "role": "DNS verification client", "address": "172.28.0.3"},
        ], "summary": "Controlled deterministic local lab is ready.", "execution_mode": "deterministic simulation", "production_authority": "none"}

    def inspect(self):
        captured_at = datetime.now(timezone.utc).isoformat()
        result = {
            "source_facts": [
                {"source": "ISC BIND 9 Configuration Reference", "fact": "allow-recursion defines which clients may perform recursive queries.", "url": "https://bind9.readthedocs.io/en/v9.21.12/reference.html#namedconf-statement-allow-recursion"},
                {"source": "ISC BIND Best Practices — Recursive", "fact": "Recursive service should be restricted to known, authorized clients because open resolvers can be abused in reflection attacks.", "url": "https://kb.isc.org/docs/bind-best-practices-recursive"},
            ],
            "local_facts": [
                {"name": "BIND configuration", "kind": "Local-system fact", "command": "named-checkconf -p /etc/bind/named.conf", "observed": "options { recursion yes; allow-recursion { any; }; };", "meaning": "The running configuration permits recursion for any client."},
                {"name": "Container configuration", "kind": "Local-system fact", "command": "docker compose ps bind-lab", "observed": "bind-lab  0.0.0.0:5353->53/udp  running", "meaning": "The lab publishes the DNS service to the host lab boundary."},
                {"name": "Detected product/version", "kind": "Local-system fact", "command": "docker compose exec bind-lab named -v", "observed": "BIND 9.18.24 (simulated fixture)", "meaning": "The controlled fixture models ISC BIND 9.18.24; this is not a live version probe."},
                {"name": "DNS client observation", "kind": "Local-system fact", "command": _RECURSION_COMMAND, "observed": "status: NOERROR, flags: qr rd ra; ANSWER: 93.184.216.34", "meaning": "A client can obtain a recursive answer from the lab server."},
            ],
        }

        for artifact in result["local_facts"]:
            artifact["captured_at"] = captured_at
            artifact["provenance"] = "Deterministic controlled BIND simulation; fixture output, no live command executed"
        return result


class DeterministicAnsibleExecutionAdapter:
    def apply(self, approved_plan):
        return "PLAY RECAP bind-lab : ok=3 changed=2 unreachable=0 failed=0 — recursion restricted and bind9 reloaded"

    def rollback(self, approved_plan):
        return "PLAY RECAP bind-lab : ok=3 changed=2 unreachable=0 failed=0 — saved BIND configuration restored and bind9 reloaded"


class DeterministicDnsVerificationAdapter:
    def __init__(self, outcomes_provider=None):
        self._outcomes_provider = outcomes_provider or (lambda: {})

    def verify_resolution(self):
        passed = self._outcomes_provider().get("resolution", True)
        return {"name": "Resolution check", "command": _RESOLUTION_COMMAND, "expected": "training.example resolves to 192.0.2.53", "observed": "status: NOERROR; ANSWER: training.example. 300 IN A 192.0.2.53" if passed else "status: SERVFAIL; ANSWER: 0", "passed": passed}

    def verify_recursion(self):
        passed = self._outcomes_provider().get("recursion", True)
        return {"name": "Recursion check", "command": _RECURSION_COMMAND, "expected": "The response refuses recursion and does not include an answer.", "observed": "status: REFUSED; recursion requested but not available" if passed else "status: NOERROR; flags: qr rd ra; ANSWER: 93.184.216.34", "passed": passed}

    def verify_restored(self):
        passed = self._outcomes_provider().get("restored", True)
        return {"name": "Restored-state verification", "command": _RESTORE_COMMAND, "expected": "The previous recursive behavior is restored in the lab.", "observed": "status: NOERROR; flags: qr rd ra; previous recursive behavior is restored" if passed else "status: SERVFAIL; restored behavior was not observed", "passed": passed}


@dataclass(frozen=True)
class BindReviewPage:
    saved_review: dict
    current_stage: str
    outcome: str | None
    notice: str
    error: str | None
    form_values: dict
    progress: list
    actions: dict
    commands: dict
    sections: dict
    lab: dict | None
    source_facts: list
    evidence: list
    finding: str | None
    explanation: str
    remediation_plan: dict
    approved: bool
    apply_output: str
    checks: list
    conclusion: str | None
    verification_interpretation: str
    rollback_output: str
    restored_check: dict | None
    audit_trail: list
    completion_title: str | None


@dataclass(frozen=True)
class SubmissionResult:
    page: BindReviewPage
    accepted: bool
    status_code: int

    @property
    def saved_review(self):
        return self.page.saved_review


class _ExpectedRejection(Exception):
    def __init__(self, message, status_code):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class BindRemediationWorkflow:
    """Authority for sequencing, policy, recovery, and presentation of a BIND review."""

    def __init__(self, inspection, ansible, verification, token_secret=None, explanation=None):
        self._inspection = inspection
        self._ansible = ansible
        self._verification = verification
        self._token_secret = token_secret or secrets.token_bytes(32)
        self._explanation = explanation or GroundedExplanationService()

    def open(self, saved_review):
        return self._project(self._normalize(saved_review))

    def submit(self, saved_review, submitted_fields, explanation_context=None):
        state = self._normalize(saved_review)
        fields = dict(submitted_fields or {})
        submitted_token = fields.get("action")
        if not isinstance(submitted_token, str) or not submitted_token:
            return self._rejected(state, "Choose a registered workflow action. " + state["notice"], 400, fields)
        action_name = next((name for name in self._available_action_names(state) if hmac.compare_digest(submitted_token, self._token(state, name))), None)
        if action_name is None:
            status = 409 if self._looks_like_token(submitted_token) else 400
            message = (
                "That action is stale or unavailable. Use a control from the current review. "
                if status == 409 else "Choose a registered workflow action. "
            ) + state["notice"]
            return self._rejected(state, message, status, fields)
        next_state = deepcopy(state)
        try:
            if action_name == "reset":
                next_state = self._fresh_state()
            else:
                handler = getattr(self, f"_do_{action_name.replace('-', '_')}")
                if action_name == "explain":
                    handler(next_state, fields, explanation_context)
                else:
                    handler(next_state, fields)
                next_state["revision"] += 1
        except _ExpectedRejection as exc:
            return self._rejected(state, exc.message, exc.status_code, fields)
        return SubmissionResult(self._project(next_state), True, 303)

    def _fresh_state(self):
        return {"version": _STATE_VERSION, "nonce": secrets.token_urlsafe(18), "revision": 0, "phase": "setup", "lab": None, "source_facts": [], "evidence": [], "finding": None, "explanation": "", "explanation_metadata": {}, "remediation_plan": {}, "expected_impact": "", "rollback_reviewed": False, "approval_record": None, "approved": False, "apply_output": "", "execution_evidence": None, "checks": [], "verification_interpretation": "", "conclusion": None, "rollback_output": "", "rollback_evidence": None, "restored_check": None, "notice": "Start the controlled local lab to begin.", "audit_trail": []}

    def _normalize(self, saved_review):
        if not isinstance(saved_review, dict):
            return self._fresh_state()
        prior_version = saved_review.get("version") if isinstance(saved_review, dict) else None
        if prior_version in {1, 2, 3, 4}:
            saved_review = deepcopy(saved_review)
            saved_review.update({"version": _STATE_VERSION, "execution_evidence": None, "rollback_evidence": None, "explanation_metadata": {}})
            if prior_version == 1:
                saved_review.update({"expected_impact": "", "rollback_reviewed": False, "approval_record": None})
        required = {"version", "nonce", "revision", "phase", "lab", "source_facts", "evidence", "finding", "explanation", "explanation_metadata", "remediation_plan", "expected_impact", "rollback_reviewed", "approval_record", "approved", "apply_output", "execution_evidence", "checks", "verification_interpretation", "conclusion", "rollback_output", "rollback_evidence", "restored_check", "notice", "audit_trail"}
        valid_phases = {"setup", "inspect", "identify", "explain", "build", "review", "approve", "apply", "verify", "conclude", "recover", "verify-restored", "complete-ready", "recovered-ready", "complete", "complete-recovered"}
        scalar_types = {
            "explanation": str,
            "expected_impact": str,
            "rollback_reviewed": bool,
            "approved": bool,
            "apply_output": str,
            "verification_interpretation": str,
            "rollback_output": str,
            "notice": str,
        }
        collection_types = {
            "source_facts": list,
            "evidence": list,
            "remediation_plan": dict,
            "checks": list,
            "audit_trail": list,
            "explanation_metadata": dict,
        }
        optional_types = {"lab": dict, "finding": str, "conclusion": str, "restored_check": dict, "approval_record": dict, "execution_evidence": dict, "rollback_evidence": dict}
        invalid_shape = (
            set(saved_review) != required
            or saved_review.get("version") != _STATE_VERSION
            or not isinstance(saved_review.get("nonce"), str)
            or not saved_review.get("nonce")
            or not isinstance(saved_review.get("revision"), int)
            or isinstance(saved_review.get("revision"), bool)
            or saved_review.get("revision") < 0
            or saved_review.get("phase") not in valid_phases
            or any(not isinstance(saved_review[key], value_type) for key, value_type in scalar_types.items())
            or any(not isinstance(saved_review[key], value_type) for key, value_type in collection_types.items())
            or any(saved_review[key] is not None and not isinstance(saved_review[key], value_type) for key, value_type in optional_types.items())
            or not all(isinstance(event, str) for event in saved_review["audit_trail"])
        )
        if invalid_shape:
            return self._fresh_state()
        try:
            json.dumps(saved_review)
        except (TypeError, ValueError):
            return self._fresh_state()
        return deepcopy(saved_review)

    def _available_action_names(self, state):
        actions = {"setup": ("start",), "inspect": ("inspect",), "identify": ("identify",), "explain": ("explain",), "build": ("draft",), "review": ("review",), "approve": ("approve",), "apply": (("apply",) if self._has_valid_approval(state) else ()), "verify": ("verify-resolution" if not state["checks"] else "verify-recursion",), "conclude": ("conclude",), "recover": ("rollback",), "verify-restored": ("verify-restored",), "complete-ready": ("complete",), "recovered-ready": ("complete",), "complete": (), "complete-recovered": ()}
        return (*actions[state["phase"]], "reset")

    def _token(self, state, action_name):
        payload = f'{state["nonce"]}:{state["revision"]}:{action_name}'.encode()
        encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        signature = hmac.new(self._token_secret, payload, hashlib.sha256).hexdigest()[:24]
        return f"br1.{encoded}.{signature}"

    @staticmethod
    def _looks_like_token(value):
        parts = value.split(".")
        return len(parts) == 3 and parts[0] == "br1" and all(parts[1:])

    def _project(self, state, error=None, form_values=None):
        phase = state["phase"]
        rank = {"setup": 0, "inspect": 1, "identify": 1, "explain": 1, "build": 2, "review": 3, "approve": 3, "apply": 4, "verify": 5, "conclude": 5, "complete-ready": 5, "recover": 6, "verify-restored": 6, "recovered-ready": 6, "complete": 7, "complete-recovered": 7}
        labels = ("Setup", "Inspect", "Build", "Review", "Apply", "Verify", "Recover", "Complete")
        commands = {
            "apply": _APPLY_COMMAND,
            "verify-resolution": _RESOLUTION_COMMAND,
            "verify-recursion": _RECURSION_COMMAND,
            "rollback": _ROLLBACK_COMMAND,
            "verify-restored": _RESTORE_COMMAND,
            "registered_artifacts": {
                "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
                "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
                "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
                "target": REGISTERED_BIND_ARTIFACTS.target,
                "effect": REGISTERED_BIND_ARTIFACTS.effect,
            },
        }
        actions = {}
        for name in self._available_action_names(state):
            actions[name] = {"token": self._token(state, name)}
            if name in commands:
                actions[name]["command"] = commands[name]
        sections = {"evidence": bool(state["evidence"]), "plan": bool(state["finding"]), "draft_form": phase == "build", "review": rank[phase] >= 3, "apply": state["approved"], "verify": bool(state["apply_output"]), "recovery": phase in {"recover", "verify-restored", "recovered-ready", "complete-recovered"}, "close": phase in {"complete-ready", "recovered-ready"}, "completion": phase in {"complete", "complete-recovered"}}
        completion_title = "Change-Risk Review complete" if phase == "complete" else "Change-Risk Review complete after recovery" if phase == "complete-recovered" else None
        safe_keys = {"finding", "explanation", "inventory", "remediation", "rollback_plan", "confirmation", "expected_impact", "rollback_confirmation", "interpretation", "conclusion"}
        safe_values = {key: str(value) for key, value in (form_values or {}).items() if key in safe_keys}
        outcome = (
            "completed"
            if phase == "complete"
            else "recovered"
            if phase == "complete-recovered"
            else None
        )
        return BindReviewPage(deepcopy(state), phase, outcome, state["notice"], error, safe_values, [{"label": label, "current": index == rank[phase]} for index, label in enumerate(labels)], actions, commands, sections, state["lab"], state["source_facts"], state["evidence"], state["finding"], state["explanation"], state["remediation_plan"], state["approved"], state["apply_output"], state["checks"], state["conclusion"], state["verification_interpretation"], state["rollback_output"], state["restored_check"], state["audit_trail"], completion_title)

    def _rejected(self, state, message, status_code, fields):
        return SubmissionResult(self._project(state, error=message, form_values=fields), False, status_code)

    @staticmethod
    def _record(state, event):
        state["audit_trail"].append(f'{datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")} — {event}')

    @staticmethod
    def _has_valid_approval(state):
        approval = state.get("approval_record")
        return (
            state.get("approved") is True
            and isinstance(approval, dict)
            and approval.get("scope") == "controlled local lab"
            and approval.get("status") == "approved"
            and approval.get("purpose") in {
                "Run the registered BIND remediation command in the deterministic lab.",
                "Run the registered BIND remediation command in the real local Docker lab.",
            }
        )

    @staticmethod
    def _reject(message, status_code=409):
        raise _ExpectedRejection(message, status_code)

    def _adapter_call(self, operation, *args, validator=None):
        try:
            result = operation(*args)
            return validator(result) if validator else result
        except Exception as exc:
            message = getattr(exc, "user_message", None) or (
                "The workflow adapter could not complete that action. No workflow gate was advanced; "
                "review the local service and try again."
            )
            raise _ExpectedRejection(message, 503) from exc

    @staticmethod
    def _has_string_fields(record, fields):
        return isinstance(record, dict) and all(
            isinstance(record[key], str) for key in fields
        )

    @staticmethod
    def _validate_lab(result):
        systems = result["systems"]
        if not isinstance(result["summary"], str) or not isinstance(systems, list):
            raise TypeError("Invalid lab result")
        if any(
            not BindRemediationWorkflow._has_string_fields(
                system, ("name", "role", "address")
            )
            for system in systems
        ):
            raise TypeError("Invalid lab system")
        return deepcopy(result)

    @staticmethod
    def _validate_inspection(result):
        source_facts = result["source_facts"]
        local_facts = result["local_facts"]
        if not isinstance(source_facts, list) or not isinstance(local_facts, list):
            raise TypeError("Invalid inspection result")
        if any(
            not BindRemediationWorkflow._has_string_fields(
                fact, ("source", "fact", "url")
            )
            for fact in source_facts
        ):
            raise TypeError("Invalid source fact")
        if any(
            not BindRemediationWorkflow._has_string_fields(
                fact, ("name", "kind", "command", "observed", "meaning", "captured_at", "provenance")
            )
            for fact in local_facts
        ):
            raise TypeError("Invalid local fact")
        required = {"BIND configuration", "Container configuration", "Detected product/version", "DNS client observation"}
        if {fact["name"] for fact in local_facts} != required:
            raise ValueError("Inspection requires all four local Evidence Artifacts")
        for fact in local_facts:
            if datetime.fromisoformat(fact["captured_at"]).tzinfo is None or not fact["provenance"].strip():
                raise ValueError("Evidence requires a timestamp with timezone and provenance")
        return deepcopy(source_facts), deepcopy(local_facts)

    @staticmethod
    def _validate_execution_output(result):
        if not isinstance(result, str) or not result.strip():
            raise TypeError("Invalid execution output")
        return result

    @staticmethod
    def _validate_check(result):
        if not BindRemediationWorkflow._has_string_fields(
            result, ("name", "command", "expected", "observed")
        ) or not isinstance(result["passed"], bool):
            raise TypeError("Invalid verification result")
        return deepcopy(result)

    @staticmethod
    def _verification_interpretation(fields, check):
        interpretation = str(fields.get("interpretation", "")).strip()
        if len(interpretation) < 20:
            BindRemediationWorkflow._reject(
                "Interpret the observed verification evidence before recording the check.",
                422,
            )
        lowered = interpretation.lower()
        required_terms = {
            "Resolution check": ("resolution", "answer", "dns"),
            "Recursion check": ("recurs",),
            "Restored-state verification": ("restor", "previous", "prior"),
        }[check["name"]]
        if not any(term in lowered for term in required_terms):
            BindRemediationWorkflow._reject(
                "Connect the interpretation to the verification question and observed evidence.",
                422,
            )
        return interpretation

    def _record_verification_check(self, operation, fields):
        check = self._adapter_call(operation, validator=self._validate_check)
        interpretation = self._verification_interpretation(fields, check)
        check.update(
            {
                "interpretation": interpretation,
                "result": "pass" if check["passed"] else "fail",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        return check

    def _do_start(self, state, _fields):
        state["lab"] = self._adapter_call(
            self._inspection.start, validator=self._validate_lab
        )
        state["phase"] = "inspect"
        state["notice"] = "Local BIND lab ready. Inspect evidence before identifying a Risk Finding."
        self._record(state, "Controlled local BIND lab started")

    def _do_inspect(self, state, _fields):
        state["source_facts"], state["evidence"] = self._adapter_call(
            self._inspection.inspect, validator=self._validate_inspection
        )
        state["phase"] = "identify"
        state["notice"] = "Evidence inspected. Identify the Risk Finding supported by all four artifacts."
        self._record(state, "BIND configuration, container context, product/version, and DNS behavior inspected")

    def _do_identify(self, state, fields):
        if fields.get("finding") != "unrestricted-recursion":
            self._reject("That interpretation is not supported by all observed artifacts. Compare the recursion setting with the DNS client output.", 422)
        state["finding"], state["phase"] = "Unrestricted DNS recursion", "explain"
        state["notice"] = "Risk Finding identified: unrestricted recursion. Explain the consequence before drafting a Mitigation."
        self._record(state, "Risk Finding identified as unrestricted DNS recursion")

    def _do_explain(self, state, fields, explanation_context=None):
        context = {
            "source_facts": state["source_facts"],
            "local_facts": state["evidence"],
            "finding": state["finding"],
            "registered_commands": {
                "apply": _APPLY_COMMAND,
                "verify_resolution": _RESOLUTION_COMMAND,
                "verify_recursion": _RECURSION_COMMAND,
                "rollback": _ROLLBACK_COMMAND,
                "verify_restored": _RESTORE_COMMAND,
            },
            "verification_checks": state["checks"],
            "rollback_plan": state["remediation_plan"].get("rollback_plan", ""),
            **(explanation_context or {}),
        }
        try:
            generated = self._explanation.generate(context)
        except UnsafeExplanationError as exc:
            self._reject(str(exc), 422)
        state["explanation"] = generated["summary"]
        state["explanation_metadata"] = generated
        state["phase"] = "build"
        state["notice"] = "Consequence explained. Manually write the inventory, Remediation Plan, and Rollback Plan."
        self._record(state, "Operator explained the consequence of unrestricted recursion")

    def _do_draft(self, state, fields):
        plan = {key: str(fields.get(key, "")).strip() for key in ("inventory", "remediation", "rollback_plan")}
        if fields.get("draft_intent") == "save":
            state["remediation_plan"] = plan
            state["notice"] = "Draft saved. Resume editing and validate the concepts when ready."
            self._record(state, "Unfinished inventory and Remediation Plan saved")
            return
        feedback = []
        inventory_lines = [line.strip() for line in plan["inventory"].splitlines() if line.strip() and not line.lstrip().startswith("#")]
        try:
            inventory_tokens = [shlex.split(line, comments=True) for line in inventory_lines]
        except ValueError:
            inventory_tokens = []
        if ["[dns]"] not in inventory_tokens:
            feedback.append("Add an inventory group named dns so the bounded playbook has an explicit Affected System.")
        if ["bind-lab", "ansible_connection=local"] not in inventory_tokens:
            feedback.append("Name the bind-lab host with an explicit local-only connection in the inventory.")
        if inventory_tokens != [["[dns]"], ["bind-lab", "ansible_connection=local"]]:
            feedback.append("Put only bind-lab with ansible_connection=local under [dns]; omit other hosts, groups, and connection overrides.")
        try:
            plays = yaml.safe_load(plan["remediation"])
        except yaml.YAMLError:
            plays = None
        structured_plays = (
            isinstance(plays, list)
            and bool(plays)
            and all(
                isinstance(play, dict)
                and isinstance(play.get("tasks"), list)
                and bool(play["tasks"])
                and all(isinstance(task, dict) for task in play["tasks"])
                for play in plays
            )
        )
        targets_dns = structured_plays and all(play.get("hosts") == "dns" for play in plays)
        tasks = [task for play in plays for task in play["tasks"]] if structured_plays else []
        configuration = []
        services = []
        allowed_play_fields = {"name", "hosts", "tasks", "become", "gather_facts"}
        allowed_task_fields = {"name", "lineinfile", "ansible.builtin.lineinfile", "service", "ansible.builtin.service"}
        bounded = structured_plays and all(set(play) <= allowed_play_fields for play in plays)
        for task in tasks:
            modules = [key for key in task if key != "name"]
            if not set(task) <= allowed_task_fields or len(modules) != 1:
                bounded = False
            for key in modules:
                arguments = task[key]
                if not isinstance(arguments, dict):
                    bounded = False
                    continue
                if key in {"lineinfile", "ansible.builtin.lineinfile"}:
                    if not set(arguments) <= {"path", "dest", "line", "state"}:
                        bounded = False
                    if "path" in arguments and "dest" in arguments:
                        bounded = False
                    configuration.append(arguments)
                elif key in {"service", "ansible.builtin.service"}:
                    if not set(arguments) <= {"name", "state"}:
                        bounded = False
                    services.append(arguments)
        if not structured_plays: feedback.append("Write the Remediation Plan as a YAML Ansible play with a tasks list.")
        elif not targets_dns: feedback.append("Target only the dns inventory group in the Remediation Plan.")
        if not bounded: feedback.append("Use bounded configuration and service modules instead of a free-form shell command. Keep this draft to lineinfile and service tasks without extra execution controls.")
        if not configuration: feedback.append("Use an Ansible lineinfile task for the bounded BIND configuration change.")
        if not services: feedback.append("Use an Ansible service task for the bounded bind9 reload or restart.")
        def restricts_recursion(task):
            return (
                isinstance(task.get("line"), str)
                and re.fullmatch(r"\s*recursion\s+no\s*;\s*", task["line"]) is not None
                and task.get("state", "present") == "present"
            )

        def targets_bind(task):
            return task.get("path", task.get("dest")) == "/etc/bind/named.conf.options"


        if not any(restricts_recursion(task) for task in configuration): feedback.append("Include the BIND concept recursion no in the configuration task line so the Risk Finding is addressed.")
        if not configuration or not all(targets_bind(task) for task in configuration): feedback.append("Identify the BIND named.conf options file that will change: /etc/bind/named.conf.options.")
        if configuration and not all(restricts_recursion(task) for task in configuration): feedback.append("Keep each configuration task focused on restricting recursion with recursion no;.")
        if not services or not all(task.get("name") == "bind9" and task.get("state") in ("reloaded", "restarted") for task in services): feedback.append("Include a bounded bind9 reload or restart after configuration changes.")
        rollback_plan = plan["rollback_plan"].lower()
        restores_configuration = (
            any(word in rollback_plan for word in ("restore", "revert", "reinstate"))
            and any(word in rollback_plan for word in ("previous", "saved", "prior"))
            and any(word in rollback_plan for word in ("bind", "config", "named.conf"))
        )
        if not restores_configuration: feedback.append("Explain how the Rollback Plan will restore the previous BIND configuration.")
        if not any(word in rollback_plan for word in ("verify", "check", "test", "confirm")): feedback.append("Explain how the Rollback Plan will verify the restored state.")
        if feedback: self._reject(" ".join(feedback), 422)
        state["remediation_plan"], state["phase"] = plan, "review"
        state["notice"] = "Remediation Plan ready for impact review."
        self._record(state, "Inventory, Remediation Plan, and Rollback Plan validated")

    def _do_review(self, state, _fields):
        fields = _fields
        if fields.get("expected_impact") != "authoritative-available-recursion-refused":
            self._reject("Select the expected impact before approval: authoritative DNS remains available while recursive service is refused.", 422)
        if fields.get("rollback_confirmation") != "reviewed":
            self._reject("Confirm that you reviewed the Rollback Plan before approval becomes available.", 422)
        state["expected_impact"] = fields["expected_impact"]
        state["rollback_reviewed"] = True
        state["phase"] = "approve"
        state["notice"] = "Impact reviewed: recursion will be restricted and bind9 reloaded; mis-scoped clients may lose recursive service. Review the Rollback Plan before approval."
        self._record(state, "Predicted impact and Rollback Plan reviewed")

    def _do_approve(self, state, fields):
        if not state["expected_impact"] or not state["rollback_reviewed"]:
            self._reject("Complete the expected impact and Rollback Plan review before creating an Approval Record.", 409)
        if fields.get("confirmation") != "local-lab": self._reject("Confirm that approval applies only to the controlled local lab.", 422)
        purpose = getattr(
            self._ansible,
            "approval_purpose",
            "Run the registered BIND remediation command in the deterministic lab.",
        )
        state["approval_record"] = {
            "scope": "controlled local lab",
            "status": "approved",
            "purpose": purpose,
        }
        state["approved"], state["phase"] = True, "apply"
        state["notice"] = "Local lab remediation approved. Select the registered apply command."
        self._record(state, "Local lab remediation approved by the Operator")

    def _do_apply(self, state, fields):
        if not self._has_valid_approval(state):
            self._reject("Apply is unavailable until a valid local Approval Record authorizes this controlled lab action.", 409)
        if fields.get("command") != _APPLY_COMMAND:
            self._reject("Select the registered apply command; arbitrary commands are not allowed.", 422)
        execution_plan = deepcopy(state["remediation_plan"])
        if getattr(self._ansible, "requires_registered_artifacts", False):
            execution_plan["registered_artifacts"] = {
                "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
                "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
                "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
            }
        outcome = self._adapter_call(
            self._ansible.apply,
            execution_plan,
            validator=self._validate_execution_output,
        )
        state["apply_output"] = outcome
        state["execution_evidence"] = {
            "command": _APPLY_COMMAND,
            "adapter_type": type(self._ansible).__name__,
            "purpose": state["approval_record"]["purpose"],
            "target": REGISTERED_BIND_ARTIFACTS.target,
            "predicted_effect": REGISTERED_BIND_ARTIFACTS.effect,
            "registered_artifacts": {
                "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
                "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
                "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
            },
            "outcome": outcome,
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "controlled_simulation_disclosure": getattr(self._ansible, "disclosure", "Controlled local lab simulation; no live command executed."),
        }
        state["phase"] = "verify"
        state["notice"] = "The registered remediation completed. Playbook success is not proof of system health; run both DNS checks."
        self._record(state, f"Registered remediation applied with {_APPLY_COMMAND}")

    def _do_verify_resolution(self, state, fields):
        if fields.get("command") != _RESOLUTION_COMMAND:
            self._reject("Select the registered normal DNS resolution command.", 422)
        check = self._record_verification_check(
            self._verification.verify_resolution, fields
        )
        state["checks"] = [check]
        state["notice"] = "Resolution evidence recorded. Run the recursion-specific check next."
        self._record(state, f"Resolution check {'passed' if check['passed'] else 'failed'}")

    def _do_verify_recursion(self, state, fields):
        if fields.get("command") != _RECURSION_COMMAND:
            self._reject("Select the registered recursion-specific verification command.", 422)
        check = self._record_verification_check(
            self._verification.verify_recursion, fields
        )
        state["checks"].append(check)
        state["phase"] = "conclude"
        state["notice"] = "Both observations are available. Interpret the output and record a pass/fail conclusion."
        self._record(state, f"Recursion check {'passed' if check['passed'] else 'failed'}")

    def _do_conclude(self, state, fields):
        conclusion = fields.get("conclusion")
        if conclusion not in {"pass", "fail"}: self._reject("Record an explicit pass or fail conclusion.", 422)
        interpretation, lowered = str(fields.get("interpretation", "")).strip(), str(fields.get("interpretation", "")).strip().lower()
        if not (len(interpretation) >= 30 and any(word in lowered for word in ("resolution", "answer")) and "recurs" in lowered): self._reject("Interpret both the normal resolution evidence and the recursion evidence before recording a conclusion.", 422)
        if len(state["checks"]) != 2 or not all(
            all(key in check for key in ("command", "expected", "observed", "interpretation", "result", "timestamp"))
            and isinstance(check["interpretation"], str)
            and check["interpretation"].strip()
            for check in state["checks"]
        ):
            self._reject("Run and interpret both required Verification Checks before recording a conclusion.", 409)
        if conclusion == "pass" and not all(check["passed"] for check in state["checks"]): self._reject("The observed evidence includes a failed check, so the review cannot conclude pass.", 422)
        state["conclusion"], state["verification_interpretation"] = conclusion, interpretation
        state["phase"] = "complete-ready" if conclusion == "pass" else "recover"
        state["notice"] = "Verification passed; the Change-Risk Review is ready to complete." if conclusion == "pass" else "Rollback is required before this failed verification can be closed."
        self._record(state, f"Operator recorded verification conclusion: {conclusion}")

    def _do_rollback(self, state, fields):
        if fields.get("command") != _ROLLBACK_COMMAND:
            self._reject("Select the registered rollback command; arbitrary commands are not allowed.", 422)
        execution_plan = deepcopy(state["remediation_plan"])
        if getattr(self._ansible, "requires_registered_artifacts", False):
            execution_plan["registered_artifacts"] = {
                "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
                "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
                "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
            }
        state["rollback_output"] = self._adapter_call(
            self._ansible.rollback,
            execution_plan,
            validator=self._validate_execution_output,
        )
        state["rollback_evidence"] = {
            "command": _ROLLBACK_COMMAND,
            "adapter_type": type(self._ansible).__name__,
            "purpose": "Restore the saved BIND configuration in the real local Docker lab." if hasattr(self._ansible, "approval_purpose") else "Restore the saved BIND configuration in the deterministic lab.",
            "target": REGISTERED_BIND_ARTIFACTS.target,
            "predicted_effect": "restore the previous BIND configuration and verify recursive behavior",
            "registered_artifacts": {
                "inventory": REGISTERED_BIND_ARTIFACTS.inventory,
                "remediation": REGISTERED_BIND_ARTIFACTS.remediation,
                "rollback": REGISTERED_BIND_ARTIFACTS.rollback,
            },
            "outcome": state["rollback_output"],
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "controlled_simulation_disclosure": getattr(self._ansible, "disclosure", "Controlled local lab simulation; no live command executed."),
        }
        state["phase"] = "verify-restored"
        state["notice"] = "The registered rollback completed. Recovery is not successful remediation; verify the restored state before closing the review."
        self._record(state, f"Rollback applied with {_ROLLBACK_COMMAND}")

    def _do_verify_restored(self, state, fields):
        if fields.get("command") != _RESTORE_COMMAND:
            self._reject("Select the registered restored-state verification command.", 422)
        state["restored_check"] = self._record_verification_check(
            self._verification.verify_restored, fields
        )
        if state["restored_check"]["passed"]:
            state["phase"], state["notice"] = "recovered-ready", "Restored-state verification passed; recovery is not successful remediation. The recovered review can now be completed."
        else:
            state["notice"] = "Restored-state verification failed. Recovery remains incomplete."
        self._record(state, f"Restored-state verification {'passed' if state['restored_check']['passed'] else 'failed'}")

    def _do_complete(self, state, _fields):
        if state["phase"] == "complete-ready":
            state["phase"], state["notice"] = "complete", "Change-Risk Review complete. The bounded local remediation passed verification."
        else:
            state["phase"], state["notice"] = "complete-recovered", "Change-Risk Review complete after recovery. Recovery is not successful remediation; the prior local lab state was verified."
        self._record(state, "Change-Risk Review completed")
