#!/usr/bin/env bash
set -euo pipefail
[[ $# == 1 ]] || { echo 'Usage: bash scripts/verify-durable-k8s.sh LOCAL_KIND_KUBECONFIG' >&2; exit 2; }
cfg=$1
context=$(kubectl --kubeconfig "$cfg" config current-context)
server=$(kubectl --kubeconfig "$cfg" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
[[ $context == kind-* && $server == https://127.0.0.1:* ]] || { echo 'Use disposable local Kind only' >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
ns="durable-lab-$(date +%s)-$$"
k(){ kubectl --kubeconfig "$cfg" -n "$ns" "$@"; }
archive=$(mktemp)
trap 'rm -f "$archive"; kubectl --kubeconfig "$cfg" delete namespace "$ns" --wait=false >/dev/null 2>&1 || true' EXIT
docker compose -f "$root/compose.yaml" -f "$root/compose.outbox.yaml" build payment notification ledger fraud checkout
arch=$(docker image inspect fintech-durable-payment:local --format '{{.Architecture}}')
docker image save --platform "linux/$arch" -o "$archive" fintech-durable-payment:local fintech-notification:local java-ledger:local synthetic-fraud:local fintech-checkout:local
kind load image-archive --name "${context#kind-}" "$archive"
helm --kubeconfig "$cfg" upgrade --install durable "$root/chart" --namespace "$ns" --create-namespace --set durablePayment.enabled=true --wait --timeout 5m
k exec kafka-0 -- /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --topic checkout-outbox --partitions 1 --replication-factor 1
k run probe --image=python:3.13-alpine --restart=Never --command -- sleep 900
k wait --for=condition=Ready pod/probe --timeout=120s
request(){ k exec probe -- python -c 'import json,sys,urllib.request,urllib.error
data=json.dumps({"orderId":"demo-k8s-outbox","amountCents":int(sys.argv[1]),"features":[0.4,0.5,0.3]}).encode();req=urllib.request.Request("http://checkout:8080/api/checkout",data=data,headers={"Content-Type":"application/json"})
try:
    with urllib.request.urlopen(req,timeout=15) as response:
        assert response.status==int(sys.argv[2]);print(json.dumps(json.load(response),sort_keys=True))
except urllib.error.HTTPError as error:
    assert error.code==int(sys.argv[2]);print(error.code)' "$1" "$2"; }
k scale statefulset kafka --replicas=0
k wait --for=delete pod/kafka-0 --timeout=120s
first=$(request 125 200)
k rollout restart deployment/payment
k rollout status deployment/payment --timeout=180s
replay=''
for attempt in {1..15}; do
  if replay=$(request 125 200); then break; fi
  sleep 2
done
test "$replay" = "$first"
test "$(request 126 409)" = 409
if k exec deployment/payment -- python service.py relay; then echo 'Unexpected relay acknowledgement during outage' >&2; exit 1; fi
k exec deployment/payment -- python -c 'from service import connect; db=connect(); assert db.execute("SELECT count(*) FROM outbox WHERE sent=0").fetchone()[0]==1; db.close()'
k scale statefulset kafka --replicas=1
k rollout status statefulset/kafka --timeout=180s
k exec kafka-0 -- /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list | grep -Fx checkout-outbox
k exec deployment/payment -- python service.py relay-unmarked
k exec deployment/payment -- python service.py relay
k apply -f "$root/k8s/durable-projector.yaml"
k wait --for=condition=Complete job/durable-projector --timeout=180s
k logs job/durable-projector
k get pvc
echo 'PASS: durable local Kubernetes checkout, payment pod replacement, Kafka outage and persistent projection verified'
