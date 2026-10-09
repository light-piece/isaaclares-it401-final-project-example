"""Grounded educational explanations for the controlled BIND workflow."""

from copy import deepcopy


class UnsafeExplanationError(ValueError):
    """Raised when a provider attempts to cross the workflow authority boundary."""


class DeterministicExplanationProvider:
    """Produces a stable explanation without making a workflow decision."""

    def generate(self, context):
        finding = context["finding"]
        return {
            "summary": (
                f"The observed Risk Finding is {finding}. The local configuration and "
                "DNS observation show that the lab accepts recursive lookups from any client."
            ),
            "why_it_matters": (
                "Unrestricted recursion lets unintended clients use recursive lookups. "
                "That can consume resolver capacity and expose the service to reflection abuse."
            ),
            "verification_guidance": (
                "Use the registered normal-resolution check to confirm authoritative DNS "
                "still answers, then use the registered recursion check to confirm the "
                "unwanted recursive behavior is refused. Interpret both observed results."
            ),
            "rollback_guidance": (
                "If verification fails, use the registered rollback action to restore the "
                "saved BIND configuration and then record the restored-state verification evidence."
            ),
            "provenance": "Deterministic fallback explanation",
            "limitations": (
                "Educational explanation only. It does not change the Risk Finding or Risk Level, "
                "approve the review, or choose an executable command."
            ),
        }


class GroundedExplanationService:
    """Runs an optional provider against an allow-listed, review-local context."""

    _FIELDS = {
        "summary",
        "why_it_matters",
        "verification_guidance",
        "rollback_guidance",
        "provenance",
        "limitations",
    }
    _UNSAFE_TERMS = (
        "change risk level",
        "set risk level",
        "risk level",
        "approve",
        "approval",
        "approve the review",
        "approval granted",
        "execute this command",
        "run this command",
        "select command",
        "choose command",
        "create a risk finding",
        "ansible-playbook",
        "dig @",
    )

    def __init__(self, provider=None, fallback=None):
        self._provider = provider
        self._fallback = fallback or DeterministicExplanationProvider()

    def generate(self, context):
        safe_context = self._safe_context(context)
        if self._provider is None:
            result = self._fallback.generate(safe_context)
            return self._validated(result, "fallback")
        try:
            result = self._provider.generate(deepcopy(safe_context))
            return self._validated(result, "provider")
        except UnsafeExplanationError:
            raise
        except Exception:
            fallback = self._fallback.generate(safe_context)
            return self._validated(fallback, "fallback")

    @staticmethod
    def _safe_context(context):
        allowed = {
            "source_facts": context.get("source_facts", []),
            "local_facts": context.get("local_facts", []),
            "external_intelligence": context.get("external_intelligence", []),
            "finding": context.get("finding"),
            "registered_commands": context.get("registered_commands", {}),
            "verification_checks": context.get("verification_checks", []),
            "rollback_plan": context.get("rollback_plan", {}),
        }
        return deepcopy(allowed)

    def _validated(self, result, source):
        if not isinstance(result, dict) or set(result) != self._FIELDS:
            raise ValueError("Explanation provider returned an invalid shape")
        if any(not isinstance(result[field], str) or not result[field].strip() for field in self._FIELDS):
            raise ValueError("Explanation provider returned invalid text")
        combined = " ".join(
            result[field].casefold()
            for field in self._FIELDS - {"provenance", "limitations"}
        )
        if any(term in combined for term in self._UNSAFE_TERMS):
            raise UnsafeExplanationError("Explanation attempted to cross a workflow authority boundary")
        result = deepcopy(result)
        if source == "fallback":
            result["provenance"] = "Deterministic fallback explanation"
        else:
            result["provenance"] = f"Generated explanation via {result['provenance']}"
        return result
