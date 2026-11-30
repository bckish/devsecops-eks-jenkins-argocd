import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PAYLOAD = {"orderId": "demo-telemetry", "amountCents": 125, "features": [0.4, 0.5, 0.3]}


def get(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.read()


def request(payload, expected):
    req = urllib.request.Request("http://checkout:8080/api/checkout", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            assert response.status == expected
            return json.load(response)
    except urllib.error.HTTPError as exc:
        with exc:
            assert exc.code == expected, exc.code
            return json.load(exc)


def wait(check):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except (OSError, KeyError, IndexError, ValueError):
            pass
        time.sleep(2)
    raise RuntimeError("telemetry verification timed out")


def query(expr):
    params = urllib.parse.urlencode({"query": expr})
    result = json.loads(get("http://prometheus:9090/api/v1/query?" + params))["data"]["result"]
    return float(result[0]["value"][1])


if sys.argv[1] == "initial":
    wait(lambda: all(json.loads(get(f"http://{service}:8080/healthz"))["status"] in ("ready", "ok") for service in ("checkout", "payment", "notification", "fraud")))
    wait(lambda: json.loads(get("http://ledger:8080/readyz"))["status"] == "ready")
    first = request(PAYLOAD, 200)
    assert request(PAYLOAD, 200) == first
    request(dict(PAYLOAD, orderId="invalid"), 400)
    request(dict(PAYLOAD, amountCents=126), 409)
elif sys.argv[1] == "outage":
    request(PAYLOAD, 502)
elif sys.argv[1] == "recovery":
    wait(lambda: json.loads(get("http://notification:8080/healthz"))["status"] == "ok")
    assert request(PAYLOAD, 200)["payment"]["status"] == "MOCK_APPROVED"
    for outcome, expected in {"success": 3, "invalid": 1, "conflict": 1, "dependency_error": 1}.items():
        wait(lambda: query(f'fintech_checkout_requests_total{{outcome="{outcome}"}}') == expected)
    wait(lambda: query('fintech_upstream_requests_total{service="notification",outcome="unavailable"}') == 1)
    wait(lambda: query('fintech_upstream_requests_total{service="payment",outcome="rejected"}') == 1)
    wait(lambda: query('fraud_predictions_total{job="fraud"}') == 5)
    wait(lambda: query('ALERTS{alertname="SyntheticCheckoutDependencyError",alertstate="firing"}') == 1)
    assert "demo-telemetry" not in get("http://checkout:8080/metrics").decode()
    print("PASS: checkout dependency outage and recovery, exact counters, fraud requests and local alert verified")
else:
    raise ValueError("invalid verification mode")
