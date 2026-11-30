#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -z ${DOCKER_HOST:-} || $DOCKER_HOST == unix://* ]]
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]]
project="frontend-cdn-$(date +%s)-$$"
d(){ docker compose -p "$project" "$@"; }
trap 'd down --volumes --remove-orphans' EXIT
d up --build -d origin edge-a edge-b
d run --rm probe python /verify.py initial
d stop origin
test -z "$(d ps --status running -q origin)"
d run --rm probe python /verify.py outage
