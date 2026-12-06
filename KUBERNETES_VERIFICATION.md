# PredictIQ Kubernetes & Helm Deployment Verification Report

**Release Version:** `2.0.0` (Phase 17 Calico NetworkPolicy, `metrics-server`, Real HPA & Read-Only RootFS Verified)  
**Verification Date:** `2026-12-06`  
**Cluster Environment:** Real multi-node Kubernetes (`kind` cluster `predictiq-k8s` with **Calico CNI `v3.29.1`** + Kubernetes **`metrics-server`**) running in GitHub Actions CI (`ubuntu-latest`)  
**CI Verification Runs (Commit `818b9f8`):**
- Manifest, Helm Lint/Template & Trivy IaC Scan: Run **`47663692878`** (`security-sbom-and-iac`: **0 CRITICAL, 0 HIGH** on all Kubernetes manifests and Helm templates)
- Real `kind` + Calico + `metrics-server` + HPA Scale-Out/In + Rollback: Run **`47663692870`** (`Real Kubernetes (kind + Calico + metrics-server) + Helm, HPA & Rollback`, `11m 19s`, **SUCCESS**)

---

## 1. Honest Cluster Environment Distinction

- **Verified Environment (`Implemented and verified in CI`):** A genuine, fully functioning **Kubernetes cluster (`kind`)** with **Calico CNI** enforcing real `NetworkPolicy` rules at the packet level, **`metrics-server`** serving real `metrics.k8s.io` CPU/memory telemetry, real `HorizontalPodAutoscaler` scale-out and scale-in, non-root `readOnlyRootFilesystem: true` pods, and Helm v3 upgrade/rollback.
- **Not Claimed (`Configured but not executed`):** No paid managed cloud Kubernetes cluster (Amazon EKS / GKE / AKS, `$73+/month` control plane) was provisioned under the zero-investment constraint. The exact same Helm chart (`infrastructure/helm/predictiq/`) and raw manifests (`infrastructure/kubernetes/`) target EKS/GKE/AKS via `values.yaml`.

---

## 2. Implemented & Hardened Kubernetes / Helm Resources

| Kubernetes Resource | Template / Manifest | Enterprise Hardening & Configuration |
| :--- | :--- | :--- |
| **Cluster CNI & Metrics** | `infrastructure/kubernetes/kind-calico-config.yaml`, `scripts/verify_k8s_deployment.sh` | `disableDefaultCNI: true` + **Calico `v3.29.1`** CNI + Kubernetes **`metrics-server`** (`--kubelet-insecure-tls` for kind) |
| **RBAC & ServiceAccount** | `templates/rbac-config-secret.yaml`, `enterprise-policies.yaml` | `automountServiceAccountToken: false`, least-privilege `Role` restricted to `get` on `predictiq-config` ConfigMap |
| **PostgreSQL 16 + `pgvector` Pod** | `templates/postgres.yaml` | `pgvector/pgvector:pg16`, **`runAsNonRoot: true` (UID/GID `999`)**, **`readOnlyRootFilesystem: true`** (`emptyDir` for `/var/run/postgresql` & `/tmp`), `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `RuntimeDefault` seccomp, `1Gi` bound PVC |
| **PredictIQ App Deployment** | `templates/app-deployment.yaml`, `backend-deployment.yaml` | `2` baseline replicas, `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`), **`runAsNonRoot: true` (UID/GID `1000`)**, **`readOnlyRootFilesystem: true`** (`emptyDir` for `/tmp` & `/app/mlartifacts`, PVC `/app/data`), `drop: [ALL]`, `startupProbe`/`readinessProbe`/`livenessProbe`, Prometheus annotations |
| **HorizontalPodAutoscaler (`autoscaling/v2`)** | `templates/governance-policies.yaml`, `values-kind.yaml` | Live CPU (`30%` target in CI load test) & Memory (`90%`) autoscaling (`minReplicas: 2`, `maxReplicas: 4`), fast `stabilizationWindowSeconds` for scale-in verification |
| **NetworkPolicy (Calico Enforced)** | `templates/governance-policies.yaml` | Restricts PostgreSQL ingress (`TCP 5432`) strictly to pods matching `app: predictiq-app` |
| **PodDisruptionBudget & Ingress** | `templates/governance-policies.yaml` | `PDB minAvailable: 1`, `networking.k8s.io/v1` Ingress (`proxy-body-size: 25m`) |
| **Multi-Replica Safe Bootstrap** | `scripts/start_production.py` | PostgreSQL session advisory lock (`pg_advisory_lock(8429103)`) serializes startup across concurrent replicas |

---

## 3. Executed End-to-End CI Verification Evidence (`scripts/verify_k8s_deployment.sh`, Run `47663692870` & `47658835662`)

1. **Helm Lint, Template & Trivy IaC (`0 CRITICAL, 0 HIGH`):** All raw Kubernetes manifests and Helm templates passed `helm lint`, `helm template`, and Trivy config scan cleanly.
2. **Calico CNI + `metrics-server` Live Metrics:** Verified `kubectl top nodes` and `kubectl top pods -n predictiq` returning live CPU/memory metrics before load generation.
3. **Multi-Replica Serving & Hardened `readOnlyRootFilesystem: true`:** Verified `Ready service endpoints across replicas: 2`, direct per-pod health, Frontend SPA, Star Schema `total_revenue: 8408516.0`, live ML Churn + SHAP (`97.21% confidence=0.816`), and Prometheus `/api/v1/metrics` — all running on non-root read-only root filesystems.
4. **Real Calico NetworkPolicy Enforcement (Packet-Level Allow + Deny):**
   - Authorized `predictiq-app` pod -> Postgres `5432`: **`NETPOL_ALLOW_APP_OK`**
   - Unauthorized probe pod -> Postgres `5432`: **`NETPOL_DENY_ENFORCED: TimeoutError timed out`**
5. **Real HPA Scale-Out AND Scale-In Execution:**
   - Baseline: `2` replicas (`cpu: 36%/30%`, `memory: 27%/90%`).
   - Under concurrent BI/ZIP/PDF load: CPU reached **`745% / 30%`** -> **HPA scaled OUT `2 -> 4` replicas**.
   - After stopping load generator: CPU settled to **`4% / 30%`** (`memory: 33%/90%`) -> **HPA scaled IN `4 -> 2` replicas**.
6. **Self-Healing & Lifecycle:** Verified live pod deletion recovery (`kubectl delete pod` -> ReplicaSet restored `2/2 Ready`), zero-downtime `helm upgrade` (`V1 -> V2`), and `helm rollback` (`V2 -> V1`).
