"""Analytics counters, tested against a small in-process imitation of Teable's record API."""
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from backend import analytics, api_server

client = TestClient(api_server.app)


@pytest.fixture
def teable(monkeypatch):
    class Fake(BaseHTTPRequestHandler):
        rows, calls, delay, status = [], [], 0, 200

        def reply(self, body, status=200):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def handle_any(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size) or "null")
            url = urlparse(self.path)
            Fake.calls.append((self.command, url.path))
            time.sleep(Fake.delay)
            if Fake.status != 200 or self.headers["Authorization"] != "Bearer secret-token":
                return self.reply({"message": "no"}, Fake.status if Fake.status != 200 else 401)
            record_id = url.path.partition("/api/table/tblTest/record")[2].strip("/")
            row = next((r for r in Fake.rows if r["id"] == record_id), None)
            if record_id and row is None:
                return self.reply({"message": "missing"}, 404)
            if self.command == "GET" and row:
                return self.reply(row)
            if self.command == "GET":
                query = parse_qs(url.query)
                skip, take = int(query["skip"][0]), int(query["take"][0])
                assert take <= 100
                return self.reply({"records": Fake.rows[skip:skip + take]})
            if self.command == "POST":
                new = [{"id": f"rec{len(Fake.rows)}", "fields": r["fields"]} for r in body["records"]]
                Fake.rows += new
                return self.reply({"records": new}, 201)
            row["fields"].update(body["record"]["fields"])
            return self.reply(row)

        do_GET = do_POST = do_PATCH = handle_any

        def log_message(self, *_):
            pass

    Fake.rows, Fake.calls = [], []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("TEABLE_BASE_URL", f"http://127.0.0.1:{server.server_port}/")
    monkeypatch.setenv("TEABLE_API_TOKEN", "secret-token")
    monkeypatch.setenv("TEABLE_TABLE_ID", "tblTest")
    monkeypatch.setattr(analytics, "counter", analytics.Counter())
    monkeypatch.setattr(analytics, "_today", lambda: "2026-12-30")
    yield Fake
    server.shutdown()
    server.server_close()


@pytest.fixture
def admin(monkeypatch):
    monkeypatch.setitem(api_server.ADMIN_SESSIONS, "test-session", ("Admin", time.time() + 60))
    return {"Authorization": "Bearer test-session"}


def send(event):
    return client.post("/api/analytics/event", json={"event": event})


def test_events_are_added_to_one_row_per_day(teable, monkeypatch):
    for event in ("entered", "entered", "generated_pdf"):
        assert send(event).status_code == 200
    assert [r["fields"] for r in teable.rows] == [{"Date": "2026-12-30", "Entered": 2, "Generated PDF": 1}]
    monkeypatch.setattr(analytics, "_today", lambda: "2026-12-31")
    send("entered")
    assert teable.rows[1]["fields"] == {"Date": "2026-12-31", "Entered": 1, "Generated PDF": 0}


def test_counting_continues_after_a_restart_and_with_empty_cells(teable, monkeypatch):
    teable.rows += [{"id": "a", "fields": {}}, {"id": "b", "fields": {"Date": "2026-12-30", "Entered": 41}}]
    send("entered")
    monkeypatch.setattr(analytics, "counter", analytics.Counter())
    send("generated_pdf")
    assert len(teable.rows) == 2
    assert teable.rows[1]["fields"] == {"Date": "2026-12-30", "Entered": 42, "Generated PDF": 1}


def test_todays_row_is_found_beyond_the_first_page(teable):
    teable.rows += [{"id": f"o{i}", "fields": {"Date": f"old{i}"}} for i in range(230)]
    teable.rows.append({"id": "now", "fields": {"Date": "2026-12-30", "Entered": 5}})
    send("entered")
    assert teable.rows[-1]["fields"]["Entered"] == 6 and len(teable.rows) == 231


def test_simultaneous_visitors_are_all_counted(teable):
    teable.delay = 0.05
    with ThreadPoolExecutor(12) as pool:
        assert all(r.status_code == 200 for r in pool.map(lambda _: send("entered"), range(48)))
    assert [r["fields"]["Entered"] for r in teable.rows] == [48]
    assert len(teable.calls) < 48, "bursts should be merged"


def test_deleted_row_recovers(teable):
    send("entered")
    teable.rows.clear()
    assert send("entered").status_code == 503
    assert send("entered").status_code == 200
    assert teable.rows[0]["fields"]["Entered"] == 1


def test_report_needs_admin_login(teable, admin):
    assert client.get("/api/admin/analytics").status_code == 401
    teable.rows += [
        {"id": "a", "fields": {"Date": "2026-12-29", "Entered": 100, "Generated PDF": 25}},
        {"id": "b", "fields": {"Date": "2026-12-30", "Entered": 3}},
        {"id": "c", "fields": {"Date": "2026-12-30", "Entered": 1, "Generated PDF": 1}},
        {"id": "d", "fields": {"Date": "notes"}}, {"id": "e", "fields": {}},
    ]
    assert client.get("/api/admin/analytics", headers=admin).json() == {
        "today": "2026-12-30",
        "days": [{"date": "2026-12-30", "entered": 4, "generated_pdf": 1},
                 {"date": "2026-12-29", "entered": 100, "generated_pdf": 25}],
    }


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_teable_errors_are_reported_without_the_token(teable, admin, status, caplog):
    teable.status = status
    assert send("entered").status_code == 503
    response = client.get("/api/admin/analytics", headers=admin)
    assert response.status_code == 502 and str(status) in response.json()["detail"]
    assert "secret-token" not in response.text + caplog.text


def test_not_configured(monkeypatch, admin):
    monkeypatch.delenv("TEABLE_API_TOKEN", raising=False)
    monkeypatch.delenv("TEABLE_TABLE_ID", raising=False)
    assert send("entered").status_code == 503
    assert "TEABLE_API_TOKEN" in client.get("/api/admin/analytics", headers=admin).json()["detail"]


def test_unknown_event_is_rejected(teable):
    assert send("anything").status_code == 422
    assert not teable.calls
