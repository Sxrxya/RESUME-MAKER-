"""Anonymous daily visitor and PDF counters, stored in a Teable table.

The table has one row per day (Indian time) and three columns: `Date` (text,
YYYY-MM-DD), `Entered` and `Generated PDF` (numbers). Nothing about the visitor
is sent or stored.

Teable has no atomic increment, so each update reads the row and writes it
back. Updates are serialised here, which is only correct while the API runs as
a single instance. Requests that arrive during an update are merged into the
next one, so a burst of visitors does not become a burst of Teable calls.
"""
import json
import logging
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

EVENTS = {"entered": "Entered", "generated_pdf": "Generated PDF"}
IST = timezone(timedelta(hours=5, minutes=30))
PAGE_SIZE = 100  # Teable Cloud's maximum
TIMEOUT_SECONDS = 8


class AnalyticsNotConfigured(RuntimeError):
    pass


class AnalyticsUnavailable(RuntimeError):
    pass


def _request(method, path="", params=None, body=None):
    token = os.environ.get("TEABLE_API_TOKEN", "").strip()
    table_id = os.environ.get("TEABLE_TABLE_ID", "").strip()
    if not token or not table_id:
        raise AnalyticsNotConfigured("TEABLE_API_TOKEN and TEABLE_TABLE_ID are not set.")
    base = (os.environ.get("TEABLE_BASE_URL") or "https://app.teable.ai").strip().rstrip("/")
    url = f"{base}/api/table/{urllib.parse.quote(table_id, safe='')}/record{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "resume-analytics",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        logger.error("Teable request failed (%s, HTTP %s)", method, exc.code)
        raise AnalyticsUnavailable(f"Teable answered with HTTP {exc.code}.") from exc
    except (OSError, ValueError) as exc:
        logger.error("Teable request failed (%s, %s)", method, type(exc).__name__)
        raise AnalyticsUnavailable("Teable could not be reached.") from exc


def _all_records():
    records = []
    while True:
        page = _request("GET", params={
            "take": PAGE_SIZE, "skip": len(records), "fieldKeyType": "name",
        })["records"]
        records += page
        if len(page) < PAGE_SIZE:
            return records


def _number(value):
    return int(value) if isinstance(value, (int, float)) else 0


def _today():
    return datetime.now(IST).strftime("%Y-%m-%d")


class _Batch:
    def __init__(self):
        self.counts = dict.fromkeys(EVENTS, 0)
        self.done = False
        self.error = None


class Counter:
    def __init__(self):
        self._batch = _Batch()
        self._batch_lock = threading.Lock()
        self._write_lock = threading.Lock()
        # A slow Teable must not use up the threads that serve PDF exports.
        self._waiting = threading.BoundedSemaphore(15)
        self._row = None  # (date, record id) of the row updated last

    def add(self, event):
        """Count one event. Returns once it is stored, or raises."""
        if not self._waiting.acquire(blocking=False):
            raise AnalyticsUnavailable("Too many counts are waiting.")
        try:
            with self._batch_lock:
                batch = self._batch
                batch.counts[event] += 1
            with self._write_lock:
                if not batch.done:
                    with self._batch_lock:
                        self._batch = _Batch()
                    try:
                        self._store(batch.counts)
                    except Exception as exc:
                        self._row = None
                        batch.error = exc
                    batch.done = True
            if batch.error:
                raise batch.error
        finally:
            self._waiting.release()

    def _store(self, counts):
        today = _today()
        if self._row and self._row[0] == today:
            record = _request("GET", f"/{self._row[1]}", {"fieldKeyType": "name"})
        else:
            record = next(
                (r for r in _all_records() if str(r["fields"].get("Date") or "").strip() == today), None
            )
        if record is None:
            fields = {"Date": today, **{EVENTS[e]: n for e, n in counts.items()}}
            created = _request("POST", body={"fieldKeyType": "name", "records": [{"fields": fields}]})
            self._row = (today, created["records"][0]["id"])
            return
        fields = {
            EVENTS[e]: _number(record["fields"].get(EVENTS[e])) + n for e, n in counts.items() if n
        }
        _request("PATCH", f"/{record['id']}", body={"fieldKeyType": "name", "record": {"fields": fields}})
        self._row = (today, record["id"])


counter = Counter()


def daily_counts():
    """Return today's date and one entry per recorded day, newest first."""
    days = {}
    for record in _all_records():
        date = str(record["fields"].get("Date") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            continue  # blank or hand-made rows
        day = days.setdefault(date, {"date": date, **dict.fromkeys(EVENTS, 0)})
        for event, column in EVENTS.items():
            day[event] += _number(record["fields"].get(column))
    return {"today": _today(), "days": sorted(days.values(), key=lambda d: d["date"], reverse=True)}
