"""Verify the actual React assets via two isolated independent NGINX edge caches."""
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

EDGES = ("edge-a", "edge-b")
EVIDENCE = Path("/evidence/cache.json")


def request(host, path, data=None, headers=None):
    req = Request(f"http://{host}:8080{path}", data=data, headers=headers or {})
    try:
        with urlopen(req, timeout=4) as response:
            return response.status, response.headers, response.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def initial():
    for _ in range(60):
        try:
            status, _, _ = request("edge-a", "/healthz")
            if status == 200:
                break
        except OSError:
            pass
        time.sleep(2)
    else:
        raise RuntimeError("frontend not ready")
    status, headers, html = request("origin", "/")
    assert status == 200 and headers["Cache-Control"] == "no-cache"
    assets = sorted(set(re.findall(rb"/assets/[A-Za-z0-9_-]+\.(?:js|css)", html)))
    assert len(assets) >= 2
    evidence = {}
    for asset in assets:
        path = asset.decode()
        status, headers, origin_data = request("origin", path)
        assert status == 200 and "immutable" in headers["Cache-Control"]
        evidence[path] = digest(origin_data)
        for edge in EDGES:
            for state in ("MISS", "HIT"):
                status, headers, data = request(edge, path)
                assert status == 200 and headers["X-Lab-Cache"] == state
                assert "immutable" in headers["Cache-Control"] and digest(data) == evidence[path]
            status, headers, data = request(edge, path, headers={"Cookie": "synthetic=1"})
            assert status == 200 and headers["X-Lab-Cache"] == "BYPASS" and digest(data) == evidence[path]
    for edge in EDGES:
        for _ in range(2):
            status, headers, data = request(edge, "/")
            assert status == 200 and headers["X-Lab-Cache"] == "BYPASS" and data == html
            status, headers, _ = request(edge, "/api/checkout", b"{}", {"Content-Type": "application/json"})
            assert status == 400 and headers["X-Lab-Cache"] == "BYPASS" and headers["Cache-Control"] == "no-store"
            status, headers, _ = request(edge, "/assets/absent.js")
            assert status == 404 and headers["X-Lab-Cache"] == "MISS"
    EVIDENCE.write_text(json.dumps(evidence))
    print("PASS: both edges cold MISS then HIT with exact asset hashes; cookie, HTML and API bypass; 404 not cached")


def outage():
    evidence = json.loads(EVIDENCE.read_text())
    for edge in EDGES:
        for path, expected in evidence.items():
            status, headers, data = request(edge, path)
            assert status == 200 and headers["X-Lab-Cache"] == "HIT" and digest(data) == expected
        status, headers, _ = request(edge, "/")
        assert status in (502, 504) and headers["X-Lab-Cache"] == "BYPASS"
    print("PASS: both warmed edge caches serve unchanged assets while origin is stopped; HTML is not falsely cached")


if sys.argv[1:] == ["initial"]:
    initial()
elif sys.argv[1:] == ["outage"]:
    outage()
else:
    raise SystemExit("expected initial or outage")
