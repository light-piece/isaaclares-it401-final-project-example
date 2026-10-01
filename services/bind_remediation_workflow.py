from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone


APPLY_COMMAND = "ansible-playbook -i inventory.ini remediate-bind.yml"
ROLLBACK_COMMAND = "ansible-playbook -i inventory.ini rollback-bind.yml"
RESOLUTION_COMMAND = "dig @bind-lab training.example A"
RECURSION_COMMAND = "dig @bind-lab example.org A +recurse"
RESTORE_COMMAND = RECURSION_COMMAND


class WorkflowError(Exception):
    def __init__(self, message, status_code=409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class DeterministicLabInspectionAdapter:
    """Local demonstration adapter with the same shape as a future Docker adapter."""

    def start(self):
        return {
            "systems": [
                {
                    "name": "bind-lab",
                    "role": "Affected System · BIND DNS server",
                    "address": "172.28.0.2:53/udp",
                },
                {
                    "name": "dns-client",
                    "role": "DNS verification client",
                    "address": "172.28.0.3",
                },
            ],
            "summary": "Controlled deterministic local lab is ready.",
        }

    def inspect(self):
        return {
            "source_facts": [
                {
                    "source": "ISC BIND 9 Configuration Reference",
                    "fact": "allow-recursion defines which clients may perform recursive queries.",
                    "url": "https://bind9.readthedocs.io/en/v9.21.12/reference.html#namedconf-statement-allow-recursion",
                },
                {
                    "source": "ISC BIND Best Practices — Recursive",
                    "fact": "Recursive service should be restricted to known, authorized clients because open resolvers can be abused in reflection attacks.",
                    "url": "https://kb.isc.org/docs/bind-best-practices-recursive",
                },
            ],
            "local_facts": [
                {
                    "name": "BIND configuration",
                    "kind": "Local-system fact",
                    "command": "named-checkconf -p /etc/bind/named.conf",
                    "observed": "options { recursion yes; allow-recursion { any; }; };",
                    "meaning": "The running configuration permits recursion for any client.",
                },
                {
                    "name": "Container configuration",
                    "kind": "Local-system fact",
                    "command": "docker compose ps bind-lab",
                    "observed": "bind-lab  0.0.0.0:5353->53/udp  running",
                    "meaning": "The lab publishes the DNS service to the host lab boundary.",
                },
                {
                    "name": "DNS client observation",
                    "kind": "Local-system fact",
                    "command": "dig @bind-lab example.org A +recurse",
                    "observed": (
                        "status: NOERROR, flags: qr rd ra; "
                        "ANSWER: 93.184.216.34"
                    ),
                    "meaning": "A client can obtain a recursive answer from the lab server.",
                },
            ],
        }


class DeterministicAnsibleExecutionAdapter:
    """Executes only named local-lab operations; it never invokes a shell."""

    def apply(self):
        return (
            "PLAY RECAP bind-lab : ok=3 changed=2 unreachable=0 failed=0 — "
            "recursion restricted and bind9 reloaded"
        )

    def rollback(self):
        return (
            "PLAY RECAP bind-lab : ok=3 changed=2 unreachable=0 failed=0 — "
            "saved BIND configuration restored and bind9 reloaded"
        )


class DeterministicDnsVerificationAdapter:
    def __init__(self, outcomes_provider=None):
        self._outcomes_provider = outcomes_provider or (lambda: {})

    def verify_resolution(self):
        passed = self._outcomes_provider().get("resolution", True)
        return {
            "name": "Resolution check",
            "command": RESOLUTION_COMMAND,
            "expected": "training.example resolves to 192.0.2.53",
            "observed": (
                "status: NOERROR; ANSWER: training.example. 300 IN A 192.0.2.53"
                if passed
                else "status: SERVFAIL; ANSWER: 0"
            ),
            "passed": passed,
        }

    def verify_recursion(self):
        passed = self._outcomes_provider().get("recursion", True)
        return {
            "name": "Recursion check",
            "command": RECURSION_COMMAND,
            "expected": "The response refuses recursion and does not include an answer.",
            "observed": (
                "status: REFUSED; recursion requested but not available"
                if passed
                else "status: NOERROR; flags: qr rd ra; ANSWER: 93.184.216.34"
            ),
            "passed": passed,
        }

    def verify_restored(self):
        passed = self._outcomes_provider().get("restored", True)
        return {
            "name": "Restored-state verification",
            "command": RESTORE_COMMAND,
            "expected": "The previous recursive behavior is restored in the lab.",
            "observed": (
                "status: NOERROR; flags: qr rd ra; previous recursive behavior is restored"
                if passed
                else "status: SERVFAIL; restored behavior was not observed"
            ),
            "passed": passed,
        }


@dataclass
class BindRemediationWorkflow:
    inspection: object
    ansible: object
    verification: object

    @staticmethod
    def initial_state():
        return {
            "stage": "setup",
            "lab": None,
            "source_facts": [],
            "evidence": [],
            "finding": None,
            "explanation": "",
            "remediation_plan": {},
            "plan_feedback": [],
            "approved": False,
            "apply_output": "",
            "checks": [],
            "verification_interpretation": "",
            "conclusion": None,
            "rollback_output": "",
            "restored_check": None,
            "notice": "Start the controlled local lab to begin.",
            "audit_trail": [],
        }

    def transition(self, current_state, action, values):
        state = deepcopy(current_state or self.initial_state())
        handlers = {
            "start": self._start,
            "inspect": self._inspect,
            "identify": self._identify,
            "explain": self._explain,
            "draft": self._submit_remediation_plan,
            "review": self._review,
            "approve": self._approve,
            "apply": self._apply,
            "verify-resolution": self._verify_resolution,
            "verify-recursion": self._verify_recursion,
            "conclude": self._conclude,
            "rollback": self._rollback,
            "verify-restored": self._verify_restored,
            "complete": self._complete,
            "reset": self._reset,
        }
        if action not in handlers:
            raise WorkflowError("Choose a registered workflow action.", 400)
        return handlers[action](state, values)

    def _record(self, state, event):
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        state["audit_trail"].append(f"{timestamp} — {event}")

    def _require(self, condition, message):
        if not condition:
            raise WorkflowError(message)

    def _adapter_call(self, operation):
        try:
            return operation()
        except Exception as exc:
            raise WorkflowError(
                "The workflow adapter could not complete that action. No workflow "
                "gate was advanced; review the local service and try again.",
                503,
            ) from exc

    def _start(self, state, _values):
        self._require(state["stage"] == "setup", "The local lab has already been started.")
        state["lab"] = self._adapter_call(self.inspection.start)
        state["stage"] = "inspect"
        state["notice"] = "Local BIND lab ready. Inspect evidence before identifying a Risk Finding."
        self._record(state, "Controlled local BIND lab started")
        return state

    def _inspect(self, state, _values):
        self._require(
            state["stage"] == "inspect",
            "Start the controlled local lab before inspection.",
        )
        inspection = self._adapter_call(self.inspection.inspect)
        state["source_facts"] = inspection["source_facts"]
        state["evidence"] = inspection["local_facts"]
        state["stage"] = "identify"
        state["notice"] = "Evidence inspected. Identify the Risk Finding supported by all three artifacts."
        self._record(state, "BIND configuration, container context, and DNS behavior inspected")
        return state

    def _identify(self, state, values):
        self._require(
            state["stage"] == "identify" and state["evidence"],
            "Inspect the evidence before identifying a Risk Finding.",
        )
        if values.get("finding") != "unrestricted-recursion":
            raise WorkflowError(
                "That interpretation is not supported by all observed artifacts. Compare the "
                "recursion setting with the DNS client output.",
                422,
            )
        state["finding"] = "Unrestricted DNS recursion"
        state["stage"] = "explain"
        state["notice"] = (
            "Risk Finding identified: unrestricted recursion. Explain the consequence "
            "before drafting a Mitigation."
        )
        self._record(state, "Risk Finding identified as unrestricted DNS recursion")
        return state

    def _explain(self, state, values):
        self._require(
            state["stage"] == "explain" and state["finding"],
            "Identify the Risk Finding before explaining it.",
        )
        explanation = values.get("explanation", "").strip()
        lowered = explanation.lower()
        concepts = (
            any(word in lowered for word in ("unintended", "unauthorized", "any client")),
            any(word in lowered for word in ("abuse", "amplification", "capacity", "resource")),
            "recurs" in lowered,
        )
        if not all(concepts):
            raise WorkflowError(
                "Explain that unrestricted recursion serves unintended clients and can be "
                "abused or consume capacity. Connect that consequence to recursive lookups.",
                422,
            )
        state["explanation"] = explanation
        state["stage"] = "build"
        state["notice"] = (
            "Consequence explained. Manually write the inventory, Remediation Plan, "
            "and Rollback Plan."
        )
        self._record(state, "Operator explained the consequence of unrestricted recursion")
        return state

    def _submit_remediation_plan(self, state, values):
        self._require(
            state["stage"] == "build" and state["explanation"],
            "Explain why the Risk Finding matters before drafting a Remediation Plan.",
        )
        remediation_plan = {
            "inventory": values.get("inventory", "").strip(),
            "remediation": values.get("remediation", "").strip(),
            "rollback_plan": values.get("rollback_plan", "").strip(),
        }
        inventory = remediation_plan["inventory"].lower()
        remediation = remediation_plan["remediation"].lower()
        feedback = []
        if "[dns]" not in inventory:
            feedback.append("Add an inventory group named dns so the bounded playbook has an explicit Affected System.")
        if not any(host in inventory for host in ("bind-lab", "localhost", "127.0.0.1")):
            feedback.append("Name the local bind-lab host or a local-only connection in the inventory.")
        if "hosts:" not in remediation or "dns" not in remediation:
            feedback.append("Target the dns inventory group in the Remediation Plan.")
        if "recursion no" not in remediation:
            feedback.append("Include the BIND concept recursion no so the Risk Finding is addressed.")
        if "named.conf" not in remediation:
            feedback.append("Identify the BIND named.conf options file that will change.")
        if "bind9" not in remediation or not any(word in remediation for word in ("reload", "reloaded", "restart", "restarted")):
            feedback.append("Include a bounded bind9 reload or restart after configuration changes.")
        if not remediation_plan["rollback_plan"]:
            feedback.append("Document a Rollback Plan before approval.")
        state["remediation_plan"] = remediation_plan
        state["plan_feedback"] = feedback
        if feedback:
            state["notice"] = (
                "The Remediation Plan is incomplete. Use the concept feedback below "
                "and revise it."
            )
            raise WorkflowError(" ".join(feedback), 422)
        state["stage"] = "review"
        state["notice"] = "Remediation Plan ready for impact review."
        self._record(state, "Inventory, Remediation Plan, and Rollback Plan validated")
        return state

    def _review(self, state, _values):
        self._require(
            state["stage"] == "review" and not state["plan_feedback"],
            "Submit a complete Remediation Plan before impact review.",
        )
        state["stage"] = "approve"
        state["notice"] = (
            "Impact reviewed: recursion will be restricted and bind9 reloaded; "
            "mis-scoped clients may lose recursive service. Review the Rollback Plan before approval."
        )
        self._record(state, "Predicted impact and Rollback Plan reviewed")
        return state

    def _approve(self, state, values):
        self._require(state["stage"] == "approve", "Review predicted impact and the Rollback Plan before approval.")
        if values.get("confirmation") != "local-lab":
            raise WorkflowError("Confirm that approval applies only to the controlled local lab.", 422)
        state["approved"] = True
        state["stage"] = "apply"
        state["notice"] = "Local lab remediation approved. Select the registered apply command."
        self._record(state, "Local lab remediation approved by the Operator")
        return state

    def _apply(self, state, values):
        self._require(
            state["stage"] == "apply" and state["approved"],
            "Approve the reviewed local remediation before applying it.",
        )
        if values.get("command") != APPLY_COMMAND:
            raise WorkflowError("Select the registered apply command; arbitrary commands are not allowed.", 422)
        state["apply_output"] = self._adapter_call(self.ansible.apply)
        state["stage"] = "verify"
        state["notice"] = "The registered remediation completed. Playbook success is not proof of system health; run both DNS checks."
        self._record(state, f"Registered remediation applied with {APPLY_COMMAND}")
        return state

    def _verify_resolution(self, state, values):
        self._require(
            state["stage"] == "verify" and state["apply_output"],
            "Apply the registered remediation before verification.",
        )
        self._require(
            not state["checks"],
            "The normal DNS resolution evidence is already recorded.",
        )
        if values.get("command") != RESOLUTION_COMMAND:
            raise WorkflowError("Select the registered normal DNS resolution command.", 422)
        check = self._adapter_call(self.verification.verify_resolution)
        state["checks"] = [item for item in state["checks"] if item["name"] != check["name"]] + [check]
        state["notice"] = "Resolution evidence recorded. Run the recursion-specific check next."
        self._record(state, f"Resolution check {'passed' if check['passed'] else 'failed'}")
        return state

    def _verify_recursion(self, state, values):
        self._require(
            state["stage"] == "verify" and state["apply_output"],
            "Apply the registered remediation before verification.",
        )
        self._require(any(item["name"] == "Resolution check" for item in state["checks"]), "Run the normal DNS resolution check before the recursion-specific check.")
        if values.get("command") != RECURSION_COMMAND:
            raise WorkflowError("Select the registered recursion-specific verification command.", 422)
        check = self._adapter_call(self.verification.verify_recursion)
        state["checks"] = [item for item in state["checks"] if item["name"] != check["name"]] + [check]
        state["stage"] = "conclude"
        state["notice"] = "Both observations are available. Interpret the output and record a pass/fail conclusion."
        self._record(state, f"Recursion check {'passed' if check['passed'] else 'failed'}")
        return state

    def _conclude(self, state, values):
        self._require(
            state["stage"] == "conclude" and len(state["checks"]) == 2,
            "Run both verification checks before recording a conclusion.",
        )
        conclusion = values.get("conclusion")
        if conclusion not in {"pass", "fail"}:
            raise WorkflowError("Record an explicit pass or fail conclusion.", 422)
        checks_passed = all(check["passed"] for check in state["checks"])
        interpretation = values.get("interpretation", "").strip()
        interpretation_terms = interpretation.lower()
        if not (
            len(interpretation) >= 30
            and any(word in interpretation_terms for word in ("resolution", "answer"))
            and "recurs" in interpretation_terms
        ):
            raise WorkflowError(
                "Interpret both the normal resolution evidence and the recursion evidence before recording a conclusion.",
                422,
            )
        if conclusion == "pass" and not checks_passed:
            raise WorkflowError("The observed evidence includes a failed check, so the review cannot conclude pass.", 422)
        state["conclusion"] = conclusion
        state["verification_interpretation"] = interpretation
        if conclusion == "pass":
            state["stage"] = "complete-ready"
            state["notice"] = "Verification passed; the Change-Risk Review is ready to complete."
        else:
            state["stage"] = "recover"
            state["notice"] = "Rollback is required before this failed verification can be closed."
        self._record(state, f"Operator recorded verification conclusion: {conclusion}")
        return state

    def _rollback(self, state, values):
        self._require(state["stage"] == "recover", "Rollback is available only after a failed verification conclusion.")
        if values.get("command") != ROLLBACK_COMMAND:
            raise WorkflowError("Select the registered rollback command; arbitrary commands are not allowed.", 422)
        state["rollback_output"] = self._adapter_call(self.ansible.rollback)
        state["stage"] = "verify-restored"
        state["notice"] = "The registered rollback completed. Verify the restored state before closing the review."
        self._record(state, f"Rollback applied with {ROLLBACK_COMMAND}")
        return state

    def _verify_restored(self, state, values):
        self._require(state["rollback_output"], "Run the registered rollback before restored-state verification.")
        if values.get("command") != RESTORE_COMMAND:
            raise WorkflowError("Select the registered restored-state verification command.", 422)
        state["restored_check"] = self._adapter_call(self.verification.verify_restored)
        if state["restored_check"]["passed"]:
            state["stage"] = "recovered-ready"
            state["notice"] = "Restored-state verification passed; the recovered review can now be completed."
        else:
            state["notice"] = "Restored-state verification failed. Recovery remains incomplete."
        self._record(state, f"Restored-state verification {'passed' if state['restored_check']['passed'] else 'failed'}")
        return state

    def _complete(self, state, _values):
        if state["stage"] == "complete-ready":
            state["stage"] = "complete"
            state["notice"] = "Change-Risk Review complete. The bounded local remediation passed verification."
        elif state["stage"] == "recovered-ready":
            state["stage"] = "complete-recovered"
            state["notice"] = "Change-Risk Review complete after recovery. The prior local lab state was verified."
        elif state["conclusion"] == "fail":
            raise WorkflowError("The review cannot complete until rollback and restored-state verification pass.")
        else:
            raise WorkflowError("Complete both verification checks and record a conclusion first.")
        self._record(state, "Change-Risk Review completed")
        return state

    def _reset(self, _state, _values):
        return self.initial_state()
