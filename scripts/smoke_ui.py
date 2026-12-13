"""Fetch a real /v1/chart response and run the UI script against it with Node. Usage: python scripts/smoke_ui.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))
from fastapi.testclient import TestClient

from rishidrishti.api.app import create_app
from rishidrishti.api.store import Store, generate_key

KEY = "k" * 24
c = TestClient(create_app(KEY, Store(":memory:", key=generate_key())))
page = c.get("/")
print("GET / ->", page.status_code, "CSP:", "Content-Security-Policy" in page.headers)
r = c.post("/v1/chart", headers={"X-API-Key": KEY}, json={
    "local_datetime": "1990-06-15T12:00:00", "latitude": 28.6139, "longitude": 77.2090, "tz_name": "Asia/Kolkata"})
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
    json.dump(r.json(), f)
res = subprocess.run(["node", str(root / "scripts" / "check_ui.mjs"), str(root / "src" / "rishidrishti" / "api" / "ui" / "index.html"), f.name],
                     capture_output=True, text=True, check=False)  # exit code is propagated below
print(res.stdout.strip() or res.stderr.strip())
sys.exit(res.returncode)
