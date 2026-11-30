import base64
import json
import os
import re
import time
import urllib.parse
import urllib.request


def get(url, auth=None):
    request = urllib.request.Request(url, headers={"Authorization": auth} if auth else {})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def wait(check):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except (OSError, KeyError, IndexError, ValueError):
            pass
        time.sleep(2)
    raise RuntimeError("observability verification timed out")


wait(lambda: all(get(f"http://{name}:8080/healthz")["status"] == "ok" for name in ("checkout", "fraud", "payment", "notification")))
wait(lambda: get("http://ledger:8080/readyz")["status"] == "ready")
wait(lambda: "services" in get("http://jaeger:16686/api/v3/services"))
payload = {"orderId": "demo-observability", "amountCents": 125, "features": [0.4, 0.5, 0.3]}
request = urllib.request.Request("http://checkout:8080/api/checkout", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
with urllib.request.urlopen(request, timeout=15) as response:
    trace_id = response.headers["x-lab-trace-id"]
    assert json.load(response)["payment"]["status"] == "MOCK_APPROVED"
assert re.fullmatch(r"[0-9a-f]{32}", trace_id)


def complete_trace(trace_id, count):
    with urllib.request.urlopen(f"http://jaeger:16686/api/v3/traces/{trace_id}", timeout=5) as response:
        documents = [json.loads(line)["result"] for line in response if line.strip()]
    spans = []
    for document in documents:
        for resource in document["resourceSpans"]:
            service = next(item["value"]["stringValue"] for item in resource["resource"]["attributes"] if item["key"] == "service.name")
            spans.extend({**span, "serviceName": service} for scope in resource["scopeSpans"] for span in scope["spans"])
    return spans if len(spans) >= count else None


trace = wait(lambda: complete_trace(trace_id, 7))
spans = {item["name"]: item for item in trace}
assert set(spans) == {"checkout request", "upstream payment", "upstream notification", "upstream ledger", "upstream fraud", "payment transaction", "notification transaction"}
assert spans["payment transaction"]["serviceName"] == "durable-payment"
assert spans["checkout request"]["serviceName"] == "checkout"
assert spans["payment transaction"]["parentSpanId"] == spans["upstream payment"]["spanId"]
assert spans["upstream payment"]["parentSpanId"] == spans["checkout request"]["spanId"]
assert spans["notification transaction"]["serviceName"] == "notification"
assert spans["notification transaction"]["parentSpanId"] == spans["upstream notification"]["spanId"]
assert spans["upstream notification"]["parentSpanId"] == spans["checkout request"]["spanId"]
assert "demo-observability" not in json.dumps(trace)

# A conflicting amount fails at payment before any notification request is made.
payload["amountCents"] = 126
conflict = urllib.request.Request("http://checkout:8080/api/checkout", data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
try:
    urllib.request.urlopen(conflict, timeout=15)
except urllib.error.HTTPError as exc:
    assert exc.code == 409
    conflict_id = exc.headers["x-lab-trace-id"]
    exc.close()
else:
    raise AssertionError("conflict unexpectedly succeeded")
assert conflict_id != trace_id and re.fullmatch(r"[0-9a-f]{32}", conflict_id)
failed = {span["name"]: span for span in wait(lambda: complete_trace(conflict_id, 5))}
assert set(failed) == {"checkout request", "upstream payment", "upstream fraud", "upstream ledger", "payment transaction"}
for operation in ("checkout request", "upstream payment", "payment transaction"):
    assert failed[operation]["status"]["code"] in (2, "STATUS_CODE_ERROR")
assert failed["payment transaction"]["parentSpanId"] == failed["upstream payment"]["spanId"]
assert "demo-observability" not in json.dumps(failed)

auth = "Basic " + base64.b64encode(f"admin:{os.environ['LAB_OBS_PASSWORD']}".encode()).decode()
base = "http://grafana:3000"
wait(lambda: get(base + "/api/health", auth)["database"] == "ok")
wait(lambda: len(get(base + "/api/dashboards/uid/fintech-checkout-local", auth)["dashboard"]["panels"]) == 3)
wait(lambda: get(base + "/api/datasources/uid/local-jaeger", auth)["url"] == "http://jaeger:16686")
params = urllib.parse.urlencode({"query": 'sum(fintech_checkout_requests_total{outcome="success"})'})
wait(lambda: float(get(base + "/api/datasources/proxy/uid/local-prometheus/api/v1/query?" + params, auth)["data"]["result"][0]["value"][1]) == 1)
params = urllib.parse.urlencode({"query": 'sum(fintech_checkout_requests_total{outcome="conflict"})'})
wait(lambda: float(get(base + "/api/datasources/proxy/uid/local-prometheus/api/v1/query?" + params, auth)["data"]["result"][0]["value"][1]) == 1)
print("PASS: seven success spans across three services, five conflict spans with correct error status, Grafana success/conflict metrics verified")
