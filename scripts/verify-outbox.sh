#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
project="fintech-outbox-$(date +%s)-$$"
d(){ docker compose -f compose.yaml -f compose.outbox.yaml --project-name "$project" "$@"; }
trap 'd down -v >/dev/null 2>&1 || true' EXIT
d up -d --build --wait kafka payment notification ledger fraud checkout
d exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --topic checkout-outbox --partitions 1 --replication-factor 1
d stop kafka
order="demo-outbox-$(date +%s)-$$"
payload="{\"orderId\":\"$order\",\"amountCents\":125,\"features\":[0.4,0.5,0.3]}"
call(){ curl --fail --silent --show-error --max-time 15 -H 'Content-Type: application/json' --data "$payload" http://127.0.0.1:18087/api/checkout; }
for _ in $(seq 1 60); do if first=$(call 2>/dev/null); then break; fi; sleep 2; done
python3 -c 'import json,sys; x=json.loads(sys.argv[1]); assert x["payment"]["status"]=="MOCK_APPROVED" and x["notification"]["status"]=="MOCK_RECORDED" and x["fraud"]["synthetic"] is True' "$first"
d restart payment
for _ in $(seq 1 30); do if second=$(call 2>/dev/null); then break; fi; sleep 1; done
python3 -c 'import json,sys; assert json.loads(sys.argv[1])==json.loads(sys.argv[2])' "$first" "$second"
conflicting="{\"orderId\":\"$order\",\"amountCents\":126,\"features\":[0.4,0.5,0.3]}"
conflict=$(curl --silent --show-error --max-time 15 -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' --data "$conflicting" http://127.0.0.1:18087/api/checkout)
test "$conflict" = 409
if d exec -T payment python service.py relay; then echo 'Broker outage unexpectedly acknowledged an event' >&2; exit 1; fi
d exec -T payment python -c 'from service import connect; db=connect(); assert db.execute("SELECT count(*) FROM outbox WHERE sent=0").fetchone()[0]==1; db.close()'
d up -d --wait kafka
d exec -T payment python service.py relay-unmarked
d exec -T payment python service.py relay
d run --rm -T --no-deps projector project --order "$order" --amount 125
echo 'PASS: actual checkout gateway retained durable payment across restart, rejected conflicting amount and projected one event after replay'
