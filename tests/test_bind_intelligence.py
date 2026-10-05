from datetime import datetime, timezone
import re

from tests.test_persisted_bind_reviews import app, client, create_review, workflow_action


class SourceResponse:
    status_code = 200

    def __init__(self, records):
        self.records = records
        self.text = '''<table><tr><th>CVE ID</th><th>Vendor Project</th><th>Product</th><th>Vulnerability Name</th><th>Date Added</th><th>Due Date</th><th>Required Action</th></tr></table>'''

    def raise_for_status(self):
        pass

    def json(self):
        return {"vulnerabilities": self.records}


def cve(identifier="CVE-2024-12345", description="Example source context"):
    return {"cve": {"id": identifier, "descriptions": [{"lang": "en", "value": description}]}}


def inspected_review(client):
    detail = create_review(client).headers["Location"]
    workflow_action(client, f"{detail}/workflow")
    workflow_action(client, f"{detail}/workflow")
    return detail


def form_token(response, name):
    return re.search(fr'name="{name}" value="([^"]+)"'.encode(), response.data).group(1).decode()


def search(client, url):
    page = client.get(url)
    return client.post(url, data={"operation": "discover", "csrf_token": form_token(page, "csrf_token")}, follow_redirects=True)


def save(client, url, page, *identifiers):
    return client.post(url, data={
        "operation": "retain", "csrf_token": form_token(page, "csrf_token"),
        "preview_token": form_token(page, "preview_token"), "candidate": list(identifiers),
    }, follow_redirects=True)


def test_inspected_product_drives_preview_and_only_selected_evidence_is_retained(app, client, monkeypatch):
    app.config["NVD_API_KEY"] = "test-key"
    requests = []

    def source_get(url, **kwargs):
        requests.append(kwargs["params"])
        return SourceResponse([cve(), cve("CVE-2024-67890")])

    monkeypatch.setattr("requests.get", source_get)
    detail = inspected_review(client)
    assert b"Find related vulnerabilities" in client.get(f"{detail}/workflow").data
    url = f"{detail}/intelligence"
    preview = search(client, url)
    assert preview.status_code == 200
    assert requests[0]["cpeName"] == "cpe:2.3:a:isc:bind:9.18.24:*:*:*:*:*:*:*"
    assert b"ISC" in preview.data and b"BIND" in preview.data and b"9.18.24" in preview.data
    assert b"exact-version" in preview.data
    assert b"Possible context, not proof" in preview.data
    assert b"No retained External Intelligence" in preview.data
    saved = save(client, url, preview, "CVE-2024-12345")
    assert saved.status_code == 200
    retained = saved.data.split(b'id="retained-evidence"')[1]
    assert b"CVE-2024-12345" in retained
    assert b"CVE-2024-67890" not in retained
    assert b"not current" in retained
    assert b"does not establish safety" in retained
    assert b"Created:" in retained and b"Retrieved:" in retained
    assert b"Operator retained or refreshed NVD CVE-2024-12345" in client.get(detail).data


def test_exact_miss_broadens_without_claiming_version_applicability(app, client, monkeypatch):
    app.config["NVD_API_KEY"] = "test-key"
    queries = []

    def source_get(url, **kwargs):
        queries.append(kwargs["params"])
        return SourceResponse([] if "cpeName" in kwargs["params"] else [cve()])

    monkeypatch.setattr("requests.get", source_get)
    detail = inspected_review(client)
    preview = search(client, f"{detail}/intelligence")
    assert queries[1] == {"virtualMatchString": "cpe:2.3:a:isc:bind", "resultsPerPage": 10}
    assert b"product-only" in preview.data
    assert b"version applicability remains unconfirmed" in preview.data
    assert b"No retained External Intelligence" in preview.data
    audit = client.get(detail).data
    assert b"exact-version search returned no candidates" in audit
    assert b"search broadened to ISC BIND" in audit


def test_retry_refreshes_acquired_fields_preserves_metadata_and_survives_restart(app, client, monkeypatch):
    from app import create_app

    app.config["NVD_API_KEY"] = "test-key"
    class AcquisitionClock:
        value = datetime(2026, 10, 1, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz):
            return cls.value

    monkeypatch.setattr("services.nvd_service.datetime", AcquisitionClock)
    current_description = "Original source description"
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse([cve(description=current_description)]))
    detail = inspected_review(client)
    url = f"{detail}/intelligence"
    first = save(client, url, search(client, url), "CVE-2024-12345")
    created = re.search(rb'<strong>Created:</strong> ([^<]+)', first.data).group(1)
    AcquisitionClock.value = datetime(2026, 10, 2, tzinfo=timezone.utc)
    current_description = "Updated acquired description"
    refreshed = save(client, url, search(client, url), "CVE-2024-12345")
    retained = refreshed.data.split(b'id="retained-evidence"')[1]
    assert retained.count(b"<h3>") == 1
    assert b"Original source description" in retained
    assert b"Updated acquired description" in retained
    assert created in retained
    assert b"2026-10-02T00:00:00+00:00" in retained
    assert b"2026-10-01T00:00:00+00:00" not in retained
    restarted = create_app("testing", {"SQLALCHEMY_DATABASE_URI": app.config["SQLALCHEMY_DATABASE_URI"]}).test_client()
    assert b"Updated acquired description" in restarted.get(url).data
    assert b"Retry External Intelligence acquisition" in restarted.get(detail).data


def test_unavailable_and_empty_acquisitions_are_audited_without_artifacts(app, client, monkeypatch):
    import requests

    app.config["NVD_API_KEY"] = "test-key"
    detail = inspected_review(client)
    url = f"{detail}/intelligence"

    def unavailable(*args, **kwargs):
        raise requests.Timeout

    monkeypatch.setattr("requests.get", unavailable)
    failed = search(client, url)
    assert b"NVD is unavailable" in failed.data
    assert b"Continue the deterministic review" in failed.data
    assert b"No retained External Intelligence" in failed.data
    assert b"NVD is unavailable" in client.get(detail).data
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse([]))
    empty = search(client, url)
    assert b"No NVD candidates found" in empty.data
    assert b"No retained External Intelligence" in empty.data
    assert b"No NVD candidates found" in client.get(detail).data
    assert b"Which Risk Finding" in client.get(f"{detail}/workflow").data


def test_exact_kev_enrichment_and_failure_retry_keep_nvd_evidence(app, client, monkeypatch):
    import requests

    app.config["NVD_API_KEY"] = "test-key"
    app.config["CISA_KEV_URL"] = "https://cisa.example/test-exact"
    kev_available = False

    def sources(url, **kwargs):
        if url == app.config["CISA_KEV_URL"]:
            if not kev_available:
                raise requests.Timeout
            response = SourceResponse([])
            response.text = response.text.replace("</table>", '<tr><td>CVE-2024-12345</td><td>ISC</td><td>BIND</td><td>Example known exploitation</td><td>2024-01-01</td><td>2024-02-01</td><td>Review vendor guidance</td></tr></table>')
            return response
        return SourceResponse([cve()])

    monkeypatch.setattr("requests.get", sources)
    detail = inspected_review(client)
    url = f"{detail}/intelligence"
    failed = save(client, url, search(client, url), "CVE-2024-12345")
    assert b"CISA KEV unavailable; status unknown" in failed.data
    assert b"CISA KEV unavailable for CVE-2024-12345" in client.get(detail).data
    kev_available = True
    retried = save(client, url, failed, "CVE-2024-12345")
    assert b"Exact CISA KEV match" in retried.data
    assert b"Review vendor guidance" in retried.data
    assert b"Example known exploitation" in retried.data
    assert b"Exact CISA KEV match for CVE-2024-12345" in client.get(detail).data
    assert b"Retry CISA KEV acquisition for CVE-2024-12345" in client.get(detail).data


def test_uninspected_stale_and_unselected_requests_cannot_save_evidence(app, client, monkeypatch):
    app.config["NVD_API_KEY"] = "test-key"
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse([cve()]))
    detail = create_review(client).headers["Location"]
    url = f"{detail}/intelligence"
    assert b"Inspect the BIND Affected System" in client.get(url).data
    other_url = f"{inspected_review(client)}/intelligence"
    token = form_token(client.get(other_url), "csrf_token")
    assert client.post(url, data={"operation": "discover", "csrf_token": token}).status_code == 422
    workflow_action(client, f"{detail}/workflow")
    workflow_action(client, f"{detail}/workflow")
    preview = search(client, url)
    assert save(client, url, preview).status_code == 422
    assert save(client, url, preview, "CVE-2099-99999").status_code == 422
    assert client.post(url, data={"operation": "discover"}).status_code == 400
    current = search(client, url)
    assert save(client, url, preview, "CVE-2024-12345").status_code == 422
    other = inspected_review(client)
    assert save(client, f"{other}/intelligence", current, "CVE-2024-12345").status_code == 422
    assert b"No retained External Intelligence" in client.get(url).data


def test_malformed_and_rate_limited_sources_preserve_saved_snapshots(app, client, monkeypatch):
    app.config["NVD_API_KEY"] = "test-key"
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse([cve()]))
    detail = inspected_review(client)
    url = f"{detail}/intelligence"
    save(client, url, search(client, url), "CVE-2024-12345")
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse([{"cve": {"id": "not-a-cve"}}]))
    malformed = search(client, url)
    assert b"NVD is unavailable" in malformed.data
    assert b"CVE-2024-12345" in malformed.data.split(b'id="retained-evidence"')[1]
    limited = SourceResponse([])
    limited.status_code = 429
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: limited)
    assert b"NVD is rate-limited. Wait before retrying." in search(client, url).data
    app.config["NVD_API_KEY"] = ""
    assert b"configure NVD_API_KEY" in search(client, url).data


def test_candidate_source_data_is_bounded_and_html_is_escaped(app, client, monkeypatch):
    app.config["NVD_API_KEY"] = "test-key"
    records = [cve(f"CVE-2024-{10000 + number}", "<script>bad()</script>" + "x" * 8000) for number in range(15)]
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse(records))
    detail = inspected_review(client)
    preview = search(client, f"{detail}/intelligence")
    assert preview.data.count(b'name="candidate"') == 10
    assert b"<script>bad()</script>" not in preview.data
    assert b"&lt;script&gt;bad()&lt;/script&gt;" in preview.data
    assert b"x" * 4001 not in preview.data


def test_failed_retention_commit_rolls_back_artifacts_and_audit(app, client, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    from extensions import db

    app.config["NVD_API_KEY"] = "test-key"
    monkeypatch.setattr("requests.get", lambda *args, **kwargs: SourceResponse([cve()]))
    detail = inspected_review(client)
    url = f"{detail}/intelligence"
    preview = search(client, url)

    def fail_commit():
        db.session.flush()
        raise SQLAlchemyError("simulated outage")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    failed = save(client, url, preview, "CVE-2024-12345")
    assert failed.status_code == 503
    assert b"Your previous data is still available" in failed.data
    assert b"No retained External Intelligence" in client.get(url).data
    assert b"Operator retained or refreshed" not in client.get(detail).data
