#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
project="fintech-telemetry-$(date +%s)-$$"
d(){ docker compose -f compose.yaml -f compose.outbox.yaml -f compose.telemetry.yaml --project-name "$project" "$@"; }
trap 'd down -v >/dev/null 2>&1 || true' EXIT
d up -d --build payment notification ledger fraud checkout prometheus
d exec -T prometheus promtool check rules /etc/prometheus/rules.yml
probe(){ d run --rm -T --no-deps telemetry-probe python /verify.py "$1"; }
probe initial
d stop notification
probe outage
d start notification
probe recovery
