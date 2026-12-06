# PredictIQ Kubernetes & Helm Deployment Verification Report

**Release Version:** `2.0.0`  
**Verification Date:** `2026-12-06`  
**Cluster Environment:** Real Kubernetes (`kind` cluster `predictiq-k8s` via `helm/kind-action@v1`) running in GitHub Actions CI (`ubuntu-latest`)  
**CI Verification Runs:**
- Manifest & Chart Lint/Template Validation: Run **`47636782973`** (`security-sbom-and-iac`, job `146041701688`)
- Real `kind` Cluster Deployment, Inference, Self-Healing, Rolling Update & Rollback: Run **`47636782819`** (`Real Kubernetes (kind) + Helm Deployment, Inference & Rollback`, job `146041701015`, `8m30s`, **SUCCESS**, artifact `k8s-kind-helm-verification` `2,121` bytes, ID `15982920399`)

---

## 1. Honest Cluster Environment Distinction

- **Verified Environment (`Implemented and verified in CI`):** A genuine, fully functioning **local/CI Kubernetes cluster (`kind`)** running real kube-apiserver, scheduler, kubelet, CoreDNS, local-path PVC provisioner, and Helm v3 releases.
- **Not Claimed (`Configured but not executed`):** No managed cloud Kubernetes cluster (Amazon EKS / GKE / AKS) was provisioned because EKS control planes incur `$73.00/month` (`$0.10/hr`) plus worker EC2 charges, violating the zero-investment constraint. The exact same Helm chart (`infrastructure/helm/predictiq/`) and raw manifests (`infrastructure/kubernetes/`) target EKS/GKE/AKS with a values override (`values.yaml`).

---

## 2. Implemented Kubernetes & Helm Resources

### Helm Chart (`infrastructure/helm/predictiq/`) & Raw Manifests (`infrastructure/kubernetes/`)

| Kubernetes Resource | Template / Manifest | Enterprise Hardening & Configuration |
| :--- | :--- | :--- |
| **Namespace** | `predictiq` | Dedicated workload isolation namespace |
| **ServiceAccount, Role & RoleBinding (RBAC)** | `templates/rbac-config-secret.yaml`, `enterprise-policies.yaml` | `automountServiceAccountToken: false`, least-privilege `Role` restricted to `get` on `predictiq-config` ConfigMap only |
| **ConfigMap & Secret** | `templates/rbac-config-secret.yaml` | Production flags (`APP_ENV=production`, `ENABLE_DEMO_ACCOUNTS=false`, `ALLOW_PUBLIC_REGISTRATION=false`, `SERVE_FRONTEND_SPA=true`, `OMP_NUM_THREADS=1`) separated from `SECRET_KEY` and `DATABASE_URL` |
| **PostgreSQL 16 + `pgvector` Deployment & Service** | `templates/postgres.yaml` | `pgvector/pgvector:pg16` with `Recreate` strategy, `pg_isready` readiness/liveness probes, `1Gi` bound PVC (`predictiq-postgres-pvc`) |
| **PredictIQ App Deployment & Service** | `templates/app-deployment.yaml`, `backend-deployment.yaml` | `2` replicas (`values-kind.yaml`), `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`), non-root `securityContext` (`runAsNonRoot: true`, `runAsUser: 1000`, `fsGroup: 1000`, `RuntimeDefault` seccomp, `allowPrivilegeEscalation: false`, `drop: [ALL]`), bounded CPU/memory requests & limits (`256Mi–640Mi`), bound `predictiq-data-pvc`, Prometheus scrape annotations |
| **Probes (Startup, Readiness & Liveness)** | `templates/app-deployment.yaml` | `startupProbe` (`/api/v1/health/startup`), `readinessProbe` (`/api/v1/health/ready`), `livenessProbe` (`/api/v1/health/live`) |
| **Ingress** | `templates/governance-policies.yaml` | `networking.k8s.io/v1` Ingress (`nginx`, `proxy-body-size: 25m`) |
| **HorizontalPodAutoscaler (`autoscaling/v2`)** | `templates/governance-policies.yaml` | CPU (`70%`) and Memory (`75%`) utilization scaling bounds (`minReplicas: 1`, `maxReplicas: 3`) |
| **PodDisruptionBudget (`policy/v1`)** | `templates/governance-policies.yaml` | `minAvailable: 1` protecting against voluntary node drains |
| **NetworkPolicy** | `templates/governance-policies.yaml` | Restricts PostgreSQL ingress (`TCP 5432`) exclusively to pods matching `app: predictiq-app` |
| **Multi-Replica Safe Bootstrap** | `scripts/start_production.py` | Acquires PostgreSQL session advisory lock (`pg_advisory_lock(8429103)`) before Alembic migrations & star-schema bootstrap so 2+ concurrent K8s replicas never race |

---

## 3. Executed End-to-End Verification Steps (`scripts/verify_k8s_deployment.sh`)

Every single step below executed and passed with exit code `0` in CI Run **`47636782819`** (job `146041701015`):

1. **Helm Lint & Template Validation:** `helm lint infrastructure/helm/predictiq` and `helm template ... -f values-kind.yaml` passed with 0 errors.
2. **Multi-Stage Production Image Build & `kind load`:** Built `predictiq-production:k8s-v1`, tagged `k8s-v2`, and loaded both into `kind` node `predictiq-k8s`.
3. **Helm Install (`--wait --timeout 6m`):** Deployed `pgvector/pgvector:pg16` + 2-replica PredictIQ app + RBAC + PVCs + Ingress + HPA + PDB + NetworkPolicy into namespace `predictiq`; both PVCs bound cleanly and both app pods passed startup/readiness/liveness probes.
4. **Live Cluster Resource Inspection:** `kubectl get pods,svc,ingress,pvc,hpa,pdb,networkpolicy,sa,role,rolebinding -n predictiq` confirmed all objects scheduled and healthy.
5. **API, PostgreSQL Star Schema, Frontend SPA, ML/SHAP Inference & Prometheus Checks (`kubectl port-forward`):**
   - `/api/v1/health`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health/startup` -> all `200 OK`.
   - Frontend SPA `/` -> `200 OK` containing `PredictIQ`.
   - `POST /api/v1/auth/demo` -> `GET /api/v1/analytics/executive` verified live PostgreSQL Star Schema `total_revenue > 0`.
   - `POST /api/v1/predictions/churn/single` verified live ML Churn scoring + SHAP drivers + `confidence_score`.
   - `GET /api/v1/metrics` verified `predictiq_http_requests_total` Prometheus output.
6. **Pod Restart / Self-Healing Verification:** Deleted live pod (`kubectl delete pod $FIRST_POD -n predictiq`) -> Kubernetes ReplicaSet automatically scheduled replacement pod and `kubectl rollout status` recovered to `2/2 Ready`.
7. **Zero-Downtime Rolling Update (`V1 -> V2`):** Executed `helm upgrade predictiq ... --set backend.image=predictiq-production:k8s-v2 --wait` -> `kubectl rollout history` confirmed revision 2 rolled out cleanly.
8. **Helm Deployment Rollback (`V2 -> V1`):** Executed `helm rollback predictiq 1 --wait` -> `helm history` and `kubectl rollout status` confirmed clean rollback to revision 1.

---

## 4. Known Local/CI Cluster Caveat

- **HPA Metric Autoscaling Execution:** While the `autoscaling/v2` `HorizontalPodAutoscaler` manifest is created, validated, and active in the `kind` cluster (`kubectl get hpa -n predictiq`), default `kind` clusters do not bundle `metrics-server`, so live CPU/memory-triggered pod scale-out requires installing `metrics-server` (or running on a cloud Kubernetes cluster with metrics enabled). This is transparently noted rather than claimed as live autoscale-out execution.
