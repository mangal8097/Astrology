"""In-process API smoke test (no server needed). Usage: python scripts/smoke_api.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fastapi.testclient import TestClient

from rishidrishti.api.app import create_app
from rishidrishti.api.store import Store, generate_key

KEY = "k" * 24
app = create_app(KEY, Store(":memory:", key=generate_key()))
c = TestClient(app)
H = {"X-API-Key": KEY}
birth = {"local_datetime": "1990-06-15T12:00:00", "latitude": 28.6139, "longitude": 77.2090,
         "tz_name": "Asia/Kolkata"}
print("health", c.get("/health").json())
print("no key ->", c.post("/v1/chart", json=birth).status_code)
r = c.post("/v1/chart", json=birth, headers=H)
print("chart ->", r.status_code, "lagna", r.json().get("lagna_rashi"))
r = c.post("/v1/analyze", headers=H, json={
    "birth": birth, "query": "Jupiter kendra from the Moon", "forecast_category": "travel",
    "forecast_period": "90d", "today": "2026-12-13",
    "events": [{"category": "travel", "start": "2019-03-01", "description": "synthetic"}]})
print("analyze ->", r.status_code)
j = r.json()
print({k: (type(v).__name__) for k, v in j.items()})
print("narrative:", j.get("narrative"), "|", j.get("narrative_provider"))
print("section authors:", json.dumps(j.get("section_authors"))[:200])
