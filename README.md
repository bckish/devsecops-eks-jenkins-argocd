# Synthetic FinTech Platform | Local DevSecOps Integration

An independent local-first microservices lab inspired by the bootcamp architecture. The checkout gateway serves a demo UI, coordinates a Go mock payment service, sends an in-memory notification event, reads an independent synthetic Java ledger, and requests an educational Python fraud score. No actual money, customer records, email, payment rails or private training code are used.

```mermaid
flowchart LR
  U[Browser checkout] --> G[Node.js gateway]
  G --> P[Go mock payment]
  G --> N[Node.js notification]
  G --> L[Java synthetic ledger]
  G --> F[Python synthetic ML score]
  CI[GitHub Actions] --> I[Local Docker images]
  I --> H[Helm / Kind]
  Git[Disposable Git fixture] --> Argo[Argo CD] --> H
```

## Reproducible checkout

Clone the repositories as siblings. The pinned revisions are independently implemented portfolio sources and are also checked out by CI:

```bash
git clone https://github.com/bckish/devsecops-eks-jenkins-argocd.git
git clone https://github.com/bckish/java-cicd-kubernetes.git
git -C java-cicd-kubernetes checkout fc233e8a615c3117a1766023b4d3b268c5c01492
git clone https://github.com/bckish/Fundamentals-of-MLOps.git
git -C Fundamentals-of-MLOps checkout fea14d46e374f02bc9a2539543f74110dbc17e15
cd devsecops-eks-jenkins-argocd
docker compose -p fintech-demo up -d --build
python3 scripts/smoke.py
```

Open `http://127.0.0.1:18087`. Use only synthetic IDs starting with `demo-` and integer cents. Stop the disposable local stack with `docker compose -p fintech-demo down -v`.

The mock payment and notification stores are process-local and bounded. They are not durable or transactional across replicas; keep one replica of each. The synthetic score is informational, not a payment decision; the ledger is read-only and does not record a payment. The UI now uses React and TypeScript, compiled with Vite into hashed static assets. The HTML uses `Cache-Control: no-cache` and versioned JavaScript/CSS use immutable caching; API requests remain uncached. This is a local CDN-style artifact demonstration, not an actual CloudFront deployment.

## Kubernetes and GitOps (local only)

Create a dedicated cluster, load all five locally built images (`fintech-payment:local`, `fintech-notification:local`, `fintech-checkout:local`, `java-ledger:local`, `synthetic-fraud:local`), and deploy the chart:

```bash
kind create cluster --name fintech-lab --image kindest/node:v1.34.3 --kubeconfig ./fintech-lab.kubeconfig
kind load docker-image --name fintech-lab fintech-payment:local fintech-notification:local fintech-checkout:local java-ledger:local synthetic-fraud:local
helm --kubeconfig ./fintech-lab.kubeconfig upgrade --install fintech chart --namespace fintech-lab --create-namespace --wait
kubectl --kubeconfig ./fintech-lab.kubeconfig -n fintech-lab port-forward --address 127.0.0.1 svc/checkout 18087:8080
```

If multi-platform import fails on Apple Silicon, use `docker image save --platform linux/arm64 -o fintech.tar` with the same five images and `kind load image-archive --name fintech-lab fintech.tar`. The local chart creates only ClusterIP services and uses non-root containers, probes, resource limits, read-only filesystem and dropped capabilities. The Java temporary directory is a bounded ephemeral volume.

For the disposable Argo CD demonstration, build a read-only Git fixture from the chart with two revisions, load its image, then install the pinned Argo CD chart and apply the dedicated manifests:

```bash
bash scripts/gitops-fixture.sh
kind load docker-image --name fintech-lab fintech-git-source:local
helm --kubeconfig ./fintech-lab.kubeconfig upgrade --install argocd argo-cd --repo https://argoproj.github.io/argo-helm --version 10.20.0 --namespace argocd --create-namespace --set server.service.type=ClusterIP --set server.ingress.enabled=false --wait
bash scripts/verify-gitops.sh ./fintech-lab.kubeconfig
```

The Git fixture has no external writer and no training code. The script waits for its ready service endpoints, refreshes the Argo CD application, advances `main` using the prepared local `next` ref and tests drift recovery of the stateless checkout. For ARM64 import issues export the fixture image using the same image-archive technique above. Delete only the disposable cluster using `kind delete cluster --name fintech-lab --kubeconfig ./fintech-lab.kubeconfig`.

## Verification and limitations

26 November 2026: Go vet/race tests and Node.js notification tests passed. All five Compose services built and ran; full synthetic checkout, payment replay, conflicting amount rejection and invalid order rejection passed. Local Helm installation on Kind v1.34.3 reached five Ready deployments and the same end-to-end check passed. Headless Chrome completed the actual checkout form without page errors. Argo CD 10.20.0 reconciled disposable local revisions `1ae7df5` and `73e174c`, became Synced/Healthy, scaled checkout to two Ready replicas and restored them after deliberate drift. The complete checkout passed again on the GitOps-deployed service. An initial source connection race was resolved by a hard refresh; the repeatable script waits for ready endpoints before refreshing.

GitHub Actions performs only runner-local builds and integration checks. No container scanner, remote registry, EKS deployment, real ledger, real notifications, or production availability is claimed. The Jenkins controller exercise below is local only.

29 November 2026: React/TypeScript build, static server tests, npm audit (zero reported vulnerabilities), Docker Compose end-to-end smoke and real browser checkout passed. Five deployments reached Ready in the disposable Kind v1.36.1 cluster and the full checkout smoke, including cache headers, passed again. The Kind CLI could not import images with this node's containerd configuration version; the verification used direct `ctr --namespace k8s.io images import` into the single disposable Kind node instead. No registry push or CDN deployment occurred.

## Jenkins frontend CI and artifact gate

```bash
bash jenkins/verify.sh
```

This builds a disposable Jenkins 2.580.3 LTS controller with the Pipeline plugin and Node 22, seeds `frontend-ci` from the repository's `Jenkinsfile`, and executes npm install, audit, tests, production build, and artifact archival. The generated lab administrator password is ephemeral. Jenkins listens on the container loopback, exposes no host ports, has no Docker socket or cloud credentials, and removes its own container and anonymous volume after verification. The current implementation uses a source snapshot baked into the local test image, not a production webhook or remote SCM checkout.

Verified 29 November 2026: the real Jenkins pipeline completed with `SUCCESS` and the archived frontend HTML was downloaded and checked through its authenticated API. Deployment approvals, remote artifact registry and production distributed agents remain separate work. See [Jenkins Docker installation](https://www.jenkins.io/doc/book/installing/docker/).

### Cold Jenkins recovery

```bash
bash jenkins/verify-backup.sh
```

The drill creates a source controller and named volume, waits for build #1 to succeed, stops the controller, and takes a checksum-verified archive of its dedicated `JENKINS_HOME`. It restores to a separate new volume and starts a second controller. Seeding is idempotent so the restored build history and account are not overwritten. Verified 29 November 2026: archive checksum, restored administrator authentication, successful build #1 and byte-identical archived HTML all passed. All test volumes and containers are removed. This is a cold backup of synthetic lab state, not an encrypted off-site backup, production recovery-time result or proof of live backup consistency.
## Durable checkout and Kafka outbox overlay (local)

```bash
bash scripts/verify-outbox.sh
```

The optional Compose overlay replaces only the base mock payment adapter with a non-root SQLite-backed service, preserving the original checkout API contract. It writes the synthetic payment and outbox row atomically and serializes local database writes; identical IDs are idempotent while conflicting amounts return HTTP 409. Kafka is reachable only inside the temporary network. The fixture sends an order through the actual React gateway API, restarts the payment service, retries the same order, deliberately repeats one acknowledged outbox event before marking it sent, and verifies a separate SQLite projection contains one entry despite two deliveries. It removes only its own test containers and volumes.

Verified 30 November 2026: all six services started; the actual checkout response was identical after payment restart, a conflicting amount was rejected, the relay retried the event, and the independent ledger projection retained exactly one synthetic record. The original Java ledger remains read-only and is not replaced by the projection. The overlay is a one-record, single-relay educational fixture, not the base Helm deployment, an automatic production worker, real payment processing or distributed exactly-once delivery.

The same outbox script now stops its own Kafka broker before the checkout request. The gateway succeeds using the durable payment transaction, a bounded relay attempt fails while Kafka is stopped, and the outbox remains pending. After the broker restarts, the replay and one-row downstream projection checks pass again. This verifies the controlled local broker-outage case without implying broker HA.

### Durable Kubernetes overlay

```bash
kind create cluster --name durable-lab --image kindest/node:v1.34.3 --kubeconfig ./durable.kubeconfig
bash scripts/verify-durable-k8s.sh ./durable.kubeconfig
kind delete cluster --name durable-lab --kubeconfig ./durable.kubeconfig
```

The default-off Helm option `durablePayment.enabled=true` mounts a PVC on the non-root payment adapter and deploys a single Kafka StatefulSet with separate persistent storage. An explicit projector Job uses an independent PVC. Verified 30 November 2026 on local Kubernetes v1.34.3: the same checkout result survived payment pod replacement during a Kafka outage; the conflicting amount returned 409; the unsuccessful relay left one pending row. The broker recovered with its original topic, two acknowledged deliveries produced exactly one projected entry, and all three PVCs reached Bound. The test retries identical requests briefly after rollout to accommodate service endpoint convergence. This is local single-replica storage and broker recovery, not a production availability or disaster recovery demonstration.

### Checkout telemetry and controlled dependency recovery

```bash
bash scripts/verify-telemetry.sh
```

The gateway reports fixed outcome counters, cumulative duration and per-upstream outcome counters at `/metrics`, without raw paths, order IDs, amounts or feature values. An optional Compose overlay runs local Prometheus and scrapes both the gateway and synthetic fraud service. The test uses the durable payment adapter (without running its Kafka relay), stops only the created notification container, verifies HTTP 502 and retries after recovery. The cumulative error-count alert is an educational fixture, not a production alert policy.

Verified 30 November 2026: the checkout metrics unit test and production build passed. The real Prometheus query API observed exactly three successful checkouts, one invalid request, one conflicting amount and one dependency error, plus five fraud predictions. Notification unavailability and payment rejection were counted separately; the local alert fired and the retry succeeded after restart. No external telemetry or notifications were sent. Production metrics access controls, distributed aggregation, tracing and SLOs remain separate follow-ups.

### Local Grafana dashboard and Jaeger trace

```bash
bash scripts/verify-observability.sh
```

The optional Compose overlay adds Jaeger 2.23.0 and Grafana 13.3.2 with provisioned local data sources and a three-panel checkout dashboard. Trace collection is disabled by default. The gateway sends four fixed client spans and one checkout server span, propagates W3C trace context to the durable payment adapter, and the adapter emits its server span. Only fixed operation names and status are exported; no checkout identifiers, amounts or model features are sent. All services are internal to the temporary network; the Grafana administrator password is generated for the lab.

Verified 30 November 2026: the real Jaeger v3 query API returned all six spans with the expected cross-service parent relationship, Grafana provisioned the three dashboard panels and its Prometheus data-source proxy returned exactly one successful checkout. The Jaeger datasource configuration was also read back; its Grafana query integration was not exercised. This is a limited direct OTLP JSON fixture, not a production SDK, sampling, batching, all-service tracing or durable telemetry pipeline.

### Notification and conflict trace extension

The same command now enables server-side W3C context propagation in the notification service, validates nonzero sampled trace identifiers, and exercises a second checkout with a conflicting amount. Verified 30 November 2026: both notification unit tests passed; Jaeger returned seven success spans across checkout, durable payment and notification, with both server spans parented to their matching gateway client span. A separate HTTP 409 trace returned five spans, with checkout/client/payment error status and no notification call. Grafana's Prometheus proxy returned one success and one conflict. Raw synthetic order identifiers are absent from both traces. The ledger and fraud calls still have gateway client spans only; production SDK instrumentation and telemetry retention remain open.
## Local React/TypeScript edge-cache lab

```bash
bash cdn/verify.sh
```

The real built checkout frontend runs behind two independent, non-root NGINX 1.30.8 reverse caches pinned by image digest. Only hashed JavaScript and CSS asset paths are cacheable. HTML, API routes, credential/cookie-bearing requests and absent assets are not stored. No ports are published; all requests run inside an isolated Docker network.

Verified 30 November 2026: both edges returned a cold MISS and warm HIT with exact SHA-256 equality to origin assets; cookie, HTML and API requests bypassed cache, and repeated absent assets stayed MISS/404. After stopping the origin, both caches served the unchanged warm assets, while the uncached HTML correctly returned an upstream error. This demonstrates local CDN caching and origin-outage behavior, not CloudFront deployment, geographic edge latency, TLS or full site availability with origin offline.
