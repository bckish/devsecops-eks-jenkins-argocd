"""Exercise only the disposable local Compose checkout gateway."""
import json
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from uuid import uuid4

BASE = "http://127.0.0.1:18087"


def call(payload):
    request = Request(BASE + "/api/checkout", data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def main():
    payload = {"orderId":"demo-"+uuid4().hex, "amountCents":12500, "features":[0.4,0.5,0.3]}
    for attempt in range(40):
        try:
            with urlopen(BASE, timeout=3) as response:
                html = response.read()
                assert b"FinTech checkout lab" in html
                assert response.headers["Cache-Control"] == "no-cache"
                asset = re.search(rb'/assets/[A-Za-z0-9_-]+\.js', html)
                assert asset
                with urlopen(Request(BASE + asset.group().decode(), method="HEAD"), timeout=3) as asset_response:
                    assert asset_response.headers["Cache-Control"] == "public, max-age=31536000, immutable"
            value = call(payload)
            break
        except (OSError, HTTPError):
            if attempt == 39:
                raise
            time.sleep(2)
    assert value["synthetic"] is True
    assert value["payment"]["status"] == "MOCK_APPROVED"
    assert value["notification"]["status"] == "MOCK_RECORDED"
    assert value["ledger"]["balanceCents"] == 10000
    assert value["fraud"]["synthetic"] is True
    assert call(payload) == value
    for changed, status in [(dict(payload, amountCents=123), 409), (dict(payload, orderId="real-order"), 400)]:
        try:
            call(changed)
            raise AssertionError("expected rejection")
        except HTTPError as exc:
            assert exc.code == status
    print("PASS: checkout UI, payment, ledger, notification, fraud, replay and validation")


if __name__ == "__main__":
    main()
