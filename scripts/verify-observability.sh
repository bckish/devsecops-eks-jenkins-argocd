#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export LAB_OBS_PASSWORD=$(openssl rand -hex 24)
project="fintech-observability-$(date +%s)-$$"
d(){ docker compose -f compose.yaml -f compose.outbox.yaml -f compose.telemetry.yaml -f compose.observability.yaml --project-name "$project" "$@"; }
trap 'd down -v >/dev/null 2>&1 || true; unset LAB_OBS_PASSWORD' EXIT
d up -d --build payment notification ledger fraud checkout prometheus jaeger grafana
d run --rm -T --no-deps observability-probe python /verify.py
