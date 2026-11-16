"""Render saved MySQL A5 evidence pages to temporary HTML for browser capture.

This performs no provider call. It reads the latest persisted summary, renders
the stored search workflow, and exercises the real missing-key path while
preserving the prior output.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from extensions import db
from models import EvidenceSummary, InvestigationRun


OUTPUT_DIR = Path("/tmp/infrarisk-a5-capture")


def write_page(name, response, expand_json=False):
    html = response.get_data(as_text=True)
    html = html.replace("<head>", '<head><base href="http://127.0.0.1:5050/">', 1)
    if expand_json:
        html = html.replace(
            "<details><summary>Validated structured output</summary>",
            "<details open><summary>Validated structured output</summary>",
        )
        html = html.replace(
            "</body>",
            '<script>window.addEventListener("load",()=>document.querySelector("details[open]").scrollIntoView());</script></body>',
        )
    (OUTPUT_DIR / f"{name}.html").write_text(html, encoding="utf-8")
    return html


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    app = create_app("production")
    with app.app_context():
        saved = db.session.scalar(
            db.select(EvidenceSummary).order_by(EvidenceSummary.id.desc())
        )
        if saved is None:
            raise SystemExit("No saved Evidence Summary is available to capture.")
        run = db.session.get(InvestigationRun, saved.run_id)
        if run is None:
            raise SystemExit("The saved summary's investigation run is missing.")
        summary_id, run_id, brief_id, browser_id = (
            saved.id,
            saved.run_id,
            saved.brief_id,
            run.browser_id,
        )

    summary_url = f"/investigations/history/{run_id}/briefs/{brief_id}/summary"
    client = app.test_client()
    with client.session_transaction() as state:
        state["investigation_browser"] = browser_id
        state["investigation_run"] = run_id
        state["investigation"] = {"case_id": run.incident_case_id, "stage": "complete"}

    search = client.get("/investigations/search?q=network+traffic&source=AWS")
    if search.status_code != 200:
        raise SystemExit(f"Search page failed with HTTP {search.status_code}.")
    write_page("search", search)

    summary_page = client.get(summary_url)
    if summary_page.status_code != 200 or b"AI-generated Evidence Summary" not in summary_page.data:
        raise SystemExit("The saved summary did not render through the application route.")
    rendered = write_page("generated", summary_page)
    write_page("structured", summary_page, expand_json=True)
    if "Historical saved summary" not in rendered:
        # Current prompt/schema changes can make earlier output historical. If
        # the result remains current, still capture the visible saved result.
        pass

    missing_key_app = create_app("production", {"GEMINI_API_KEY": None})
    missing_key_client = missing_key_app.test_client()
    with missing_key_client.session_transaction() as state:
        state["investigation_browser"] = browser_id
        state["investigation_run"] = run_id
        state["investigation"] = {"case_id": run.incident_case_id, "stage": "complete"}
    page = missing_key_client.get(summary_url)
    actions = re.findall(rb'name="summary_action" value="([^"]+)"', page.data)
    if page.status_code != 200 or len(actions) < 2:
        raise SystemExit("The saved result did not expose deliberate regeneration.")
    failed = missing_key_client.post(
        summary_url,
        data={"summary_action": actions[-1].decode("ascii")},
        follow_redirects=True,
    )
    html = write_page("missing-key", failed)
    if b"GEMINI_API_KEY is not configured" not in failed.data:
        raise SystemExit("The missing-key failure was not rendered as expected.")
    if b"AI-generated Evidence Summary" not in failed.data:
        raise SystemExit("The previous saved summary did not remain visible after failure.")

    metadata = {
        "summary_id": summary_id,
        "run_id": run_id,
        "brief_id": brief_id,
        "model": saved.model,
        "prompt_version": saved.prompt_version,
        "schema_version": saved.schema_version,
        "context_version": saved.context_version,
        "generated_at": saved.created_at.isoformat(),
        "missing_key_failure_preserved_saved_output": True,
        "missing_key_message_visible": "GEMINI_API_KEY is not configured" in html,
    }
    (OUTPUT_DIR / "metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
