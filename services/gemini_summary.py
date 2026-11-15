"""One bounded Gemini REST call; no retries, tools, or provider fallback."""
import json
import re

import requests

from services.evidence_summary_contract import FIXED_REQUEST, OUTPUT_SCHEMA, SYSTEM_TASK, SummaryError


def provider_schema(schema):
    """Keep local validation bounds out of Gemini's narrower response-schema dialect."""
    if isinstance(schema, dict):
        return {
            key: provider_schema(value)
            for key, value in schema.items()
            if key not in {"minLength", "maxLength", "minItems", "maxItems"}
        }
    if isinstance(schema, list):
        return [provider_schema(value) for value in schema]
    return schema


class GeminiSummaryProvider:
    def __init__(self, config):
        self.key = config.get("GEMINI_API_KEY")
        self.model = config["GEMINI_MODEL"]
        self.timeout = config["SUMMARY_TIMEOUT_SECONDS"]
        self.max_chars = config["SUMMARY_MAX_OUTPUT_CHARS"]
        self.settings = {"temperature": 0, "maxOutputTokens": config["SUMMARY_MAX_OUTPUT_TOKENS"]}

    def generate(self, context):
        if not self.key:
            raise SummaryError("Evidence Summary generation is unavailable: GEMINI_API_KEY is not configured.")
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,120}", self.model):
            raise SummaryError("Evidence Summary generation has an invalid model configuration.")
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_TASK}]},
            "contents": [{"role": "user", "parts": [
                {"text": FIXED_REQUEST}, {"text": json.dumps(context, sort_keys=True, ensure_ascii=False)}]}],
            "generationConfig": {**self.settings, "responseMimeType": "application/json",
                "responseJsonSchema": provider_schema(OUTPUT_SCHEMA)},
        }
        try:
            response = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                headers={"x-goog-api-key": self.key}, json=body, timeout=self.timeout,
            )
            if response.status_code == 429:
                raise SummaryError("The generation rate or quota limit was reached. Try again later; no summary was saved.")
            if response.status_code != 200:
                raise SummaryError("The generation provider is unavailable. No Evidence Summary was saved.")
            payload = response.json()
            candidates = payload.get("candidates", [])
            if payload.get("promptFeedback", {}).get("blockReason") or len(candidates) != 1:
                raise ValueError("refused")
            candidate = candidates[0]
            if candidate.get("finishReason") != "STOP":
                raise ValueError("unfinished")
            parts = candidate["content"]["parts"]
            if not parts or any(
                not isinstance(part, dict)
                or set(part) - {"text", "thoughtSignature"}
                or not isinstance(part.get("text"), str)
                or ("thoughtSignature" in part and not isinstance(part["thoughtSignature"], str))
                for part in parts
            ):
                raise ValueError("empty")
            raw = "".join(part["text"] for part in parts)
            if not raw.strip() or len(raw) > self.max_chars:
                raise ValueError("size")
            return raw
        except SummaryError:
            raise
        except requests.Timeout:
            raise SummaryError("Evidence Summary generation timed out. Try again later; no summary was saved.") from None
        except requests.RequestException:
            raise SummaryError("The generation provider could not be reached. No Evidence Summary was saved.") from None
        except (ValueError, KeyError, TypeError, AttributeError):
            raise SummaryError("The provider returned empty, refused, truncated, or invalid output. No summary was saved.") from None
