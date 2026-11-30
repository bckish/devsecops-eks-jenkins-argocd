"""Synthetic durable checkout payment adapter and local Kafka outbox."""
import argparse
import json
import os
import re
import secrets
import sqlite3
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from confluent_kafka import Consumer, Producer

TOPIC = "checkout-outbox"
STATE = "/state/payments.db"


def payment_span(header, started, code):
    if os.getenv("TRACE_LAB_ENABLED") != "1" or not re.fullmatch(r"00-[0-9a-f]{32}-[0-9a-f]{16}-01", header or ""):
        return
    _, trace_id, parent_id, _ = header.split("-")
    if trace_id == "0" * 32 or parent_id == "0" * 16:
        return
    data = {"resourceSpans": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "durable-payment"}}]},
            "scopeSpans": [{"scope": {"name": "portfolio-lab"}, "spans": [{"traceId": trace_id, "spanId": secrets.token_hex(8), "parentSpanId": parent_id,
            "name": "payment transaction", "kind": 2, "startTimeUnixNano": str(started), "endTimeUnixNano": str(time.time_ns()), "status": {"code": 1 if code < 400 else 2}}]}]}]}
    try:
        request = urllib.request.Request("http://jaeger:4318/v1/traces", data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=2) as response:
            response.read(1024)
    except OSError:
        pass


def connect():
    db = sqlite3.connect(STATE, timeout=5)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, amount INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY REFERENCES payments(id), payload TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0);
    """)
    return db


def record(payload):
    if not isinstance(payload, dict) or set(payload) != {"orderId", "amountCents"}:
        raise ValueError("invalid payment fields")
    ident, amount = payload["orderId"], payload["amountCents"]
    if not isinstance(ident, str) or not re.fullmatch(r"demo-[A-Za-z0-9-]{1,48}", ident) or type(amount) is not int or not 1 <= amount <= 100000:
        raise ValueError("invalid synthetic payment")
    result = {"orderId": ident, "amountCents": amount, "status": "MOCK_APPROVED", "synthetic": True}
    db = connect()
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT amount FROM payments WHERE id=?", (ident,)).fetchone()
            if row is not None:
                return (200, result) if row[0] == amount else (409, {"error": "order amount conflict"})
            if db.execute("SELECT count(*) FROM payments").fetchone()[0] >= 1000:
                return 503, {"error": "demo capacity reached"}
            db.execute("INSERT INTO payments VALUES (?,?)", (ident, amount))
            db.execute("INSERT INTO outbox(id,payload) VALUES (?,?)", (ident, json.dumps(result, sort_keys=True)))
        return 201, result
    finally:
        db.close()


class Handler(BaseHTTPRequestHandler):
    def send(self, code, result):
        data = json.dumps(result).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send(200, {"status": "ok"}) if self.path == "/healthz" else self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/payments":
            return self.send(404, {"error": "not found"})
        started = time.time_ns()
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 4096:
                raise ValueError("invalid body size")
            code, value = record(json.loads(self.rfile.read(size)))
        except (ValueError, UnicodeError):
            code, value = 400, {"error": "invalid synthetic payment"}
        except sqlite3.Error:
            code, value = 503, {"error": "local database unavailable"}
        self.send(code, value)
        payment_span(self.headers.get("traceparent"), started, code)


def relay(unmarked):
    producer = Producer({"bootstrap.servers": "kafka:9092", "enable.idempotence": True, "message.timeout.ms": 10000})
    errors = []
    db = connect()
    try:
        rows = db.execute("SELECT id,payload FROM outbox WHERE sent=0 ORDER BY id").fetchall()
        for ident, payload in rows:
            producer.produce(TOPIC, key=ident, value=payload, on_delivery=lambda error, _: errors.append(str(error)) if error else None)
            if producer.flush(20) or errors:
                raise RuntimeError("Kafka acknowledgement failed")
            if not unmarked:
                with db:
                    db.execute("UPDATE outbox SET sent=1 WHERE id=?", (ident,))
        pending = db.execute("SELECT count(*) FROM outbox WHERE sent=0").fetchone()[0]
        assert len(rows) == 1 and pending == (1 if unmarked else 0)
        print(f"PASS: acknowledged {len(rows)} event, pending {pending}")
    finally:
        db.close()


def project(ident, amount):
    db = sqlite3.connect("/state/ledger.db")
    db.execute("CREATE TABLE IF NOT EXISTS ledger (id TEXT PRIMARY KEY, amount INTEGER NOT NULL)")
    consumer = Consumer({"bootstrap.servers": "kafka:9092", "group.id": "checkout-lab-ledger", "auto.offset.reset": "earliest", "enable.auto.commit": False})
    consumer.subscribe([TOPIC])
    inserts = duplicates = 0
    try:
        deadline = time.monotonic() + 60
        while inserts + duplicates < 2 and time.monotonic() < deadline:
            msg = consumer.poll(1)
            if msg is None:
                continue
            if msg.error():
                raise RuntimeError(str(msg.error()))
            event = json.loads(msg.value())
            assert event == {"orderId": ident, "amountCents": amount, "status": "MOCK_APPROVED", "synthetic": True}
            with db:
                existing = db.execute("SELECT amount FROM ledger WHERE id=?", (ident,)).fetchone()
                if existing:
                    assert existing[0] == amount
                    duplicates += 1
                else:
                    db.execute("INSERT INTO ledger VALUES (?,?)", (ident, amount))
                    inserts += 1
            consumer.commit(message=msg, asynchronous=False)
        assert (inserts, duplicates) == (1, 1)
        assert db.execute("SELECT id,amount FROM ledger").fetchall() == [(ident, amount)]
        print("PASS: duplicate Kafka delivery yielded one durable synthetic ledger entry")
    finally:
        consumer.close()
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["serve", "relay-unmarked", "relay", "project"])
    parser.add_argument("--order")
    parser.add_argument("--amount", type=int)
    args = parser.parse_args()
    if args.mode == "serve":
        connect().close()
        ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
    elif args.mode == "project":
        project(args.order, args.amount)
    else:
        relay(args.mode == "relay-unmarked")
