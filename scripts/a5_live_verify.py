"""Run one real Gemini Evidence Summary through Flask and existing MySQL.

This intentionally creates a new browser-owned educational investigation and
one persisted summary. It never prints credentials or raw provider payloads.
Run only when a dedicated, non-billing Gemini project is configured.
"""

import json
import re
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from extensions import db
from models import EvidenceSummary, InvestigationRun


def main():
    if "--live" not in sys.argv:
        raise SystemExit("Pass --live to make one real Gemini request and write to MySQL.")

    app = create_app("production")
    if not app.config.get("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is not configured; no investigation was created.")

    client = app.test_client()
    if "--existing-run" in sys.argv:
        with app.app_context():
            previous = db.session.scalar(
                db.select(EvidenceSummary).order_by(EvidenceSummary.id.desc())
            )
            if previous is None:
                raise SystemExit("No saved Evidence Summary exists to update.")
            run = db.session.get(InvestigationRun, previous.run_id)
            run_id, brief_id, browser_id = previous.run_id, previous.brief_id, run.browser_id
        with client.session_transaction() as browser_session:
            browser_session["investigation_browser"] = browser_id
            browser_session["investigation_run"] = run_id
            browser_session["investigation"] = {
                "case_id": run.incident_case_id,
                "stage": "complete",
            }
    else:
        started = client.post("/investigations")
        if started.status_code != 303:
            raise SystemExit(f"Could not start an investigation (HTTP {started.status_code}).")
        case_url = started.headers["Location"]

        for action in ("discover", "inspect", "explain"):
            response = client.post(case_url, data={"action": action})
            if response.status_code != 303:
                raise SystemExit(f"Investigation step {action} failed (HTTP {response.status_code}).")
        client.post(case_url, data={"action": "finding", "lead_strength": "credible"})
        client.post(case_url, data={"action": "control"})
        brief_response = client.post(
            case_url,
            data={"action": "brief", "change_ticket": "CHG-1051"},
        )
        if brief_response.status_code != 303:
            raise SystemExit(f"Could not complete the brief (HTTP {brief_response.status_code}).")
        with client.session_transaction() as browser_session:
            browser_id = browser_session["investigation_browser"]
            run_id = browser_session["investigation_run"]
        with app.app_context():
            run = db.session.get(InvestigationRun, run_id)
            brief_id = run.state["brief_id"]
    summary_url = f"/investigations/history/{run_id}/briefs/{brief_id}/summary"

    page = client.get(summary_url)
    token = re.search(rb'name="summary_action" value="([^"]+)"', page.data)
    if page.status_code != 200 or not token:
        raise SystemExit("The completed brief did not expose a generation action.")
    result = client.post(
        summary_url,
        data={"summary_action": token.group(1).decode("ascii")},
        follow_redirects=True,
    )
    if result.status_code != 200 or b"AI-generated Evidence Summary" not in result.data:
        page_html = result.get_data(as_text=True)
        error = re.search(
            r'<p class="workflow-message error" role="alert">(.*?)</p>',
            page_html,
            re.DOTALL,
        )
        message = re.sub(r"<[^>]+>", "", error.group(1)).strip() if error else "No safe message rendered."
        raise SystemExit(f"Live generation failed (HTTP {result.status_code}): {unescape(message)}")

    with app.app_context():
        saved = db.session.scalar(
            db.select(EvidenceSummary)
            .where(
                EvidenceSummary.run_id == run_id,
                EvidenceSummary.brief_id == brief_id,
            )
            .order_by(EvidenceSummary.id.desc())
        )
        if saved is None:
            raise SystemExit("The UI reported success but no MySQL summary row was found.")
        output = saved.output
        summary_metadata = {
            "summary_id": saved.id,
            "run_id": saved.run_id,
            "brief_id": saved.brief_id,
            "provider": saved.provider,
            "model": saved.model,
            "generated_at_utc": saved.created_at.isoformat(),
            "fixed_request": saved.fixed_request,
            "prompt_version": saved.prompt_version,
            "schema_version": saved.schema_version,
            "context_version": saved.context_version,
            "input_fingerprint": saved.input_fingerprint,
            "sources": saved.source_mapping,
            "output": output,
        }

    reopened = client.get(summary_url)
    if reopened.status_code != 200 or b"AI-generated Evidence Summary" not in reopened.data:
        raise SystemExit("Saved summary did not reopen from MySQL.")
    print(json.dumps(summary_metadata, indent=2, ensure_ascii=False))
    print(f"Reopened saved summary in owning browser session: HTTP {reopened.status_code}")


if __name__ == "__main__":
    main()
