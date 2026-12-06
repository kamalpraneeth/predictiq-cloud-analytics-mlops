#!/usr/bin/env bash
# End-to-end real Kubernetes (kind + Calico CNI + metrics-server) + Helm verification:
# Deploy, Resource Metrics, Multi-Replica Serving, Real NetworkPolicy Enforcement,
# Real HPA Scale-Out & Scale-In, Pod Self-Healing, Rolling Update & Rollback
set -euo pipefail

NS="predictiq"
RELEASE="predictiq"
IMAGE_V1="predictiq-production:k8s-v1"
IMAGE_V2="predictiq-production:k8s-v2"

PF_PID=""
cleanup() {
  rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "=== K8s Diagnostic Dump on Failure (exit=$rc) ==="
    kubectl get all,pvc,hpa,networkpolicy,events -n "$NS" || true
    kubectl get pods -n kube-system || true
    kubectl logs -l app=${RELEASE}-app -n "$NS" --tail=80 || true
  fi
  if [ -n "$PF_PID" ]; then kill "$PF_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT

echo "=== 1. Helm Lint & Template Validation ==="
helm lint infrastructure/helm/predictiq
helm template "$RELEASE" infrastructure/helm/predictiq --namespace "$NS" -f infrastructure/helm/predictiq/values-kind.yaml >/dev/null

echo "=== 2. Install Calico CNI (Real NetworkPolicy Enforcement) & Kubernetes metrics-server ==="
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.29.1/manifests/calico.yaml
kubectl set env daemonset/calico-node -n kube-system FELIX_IGNORELOOSERPF=true
kubectl rollout status daemonset/calico-node -n kube-system --timeout=240s
kubectl rollout status deployment/calico-kube-controllers -n kube-system --timeout=180s
kubectl rollout status deployment/coredns -n kube-system --timeout=180s

kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system --type='json' -p='[
  {"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"},
  {"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--metric-resolution=15s"}
]'
kubectl rollout status deployment/metrics-server -n kube-system --timeout=180s

echo "Waiting for metrics-server node metrics..."
for i in $(seq 1 24); do
  if kubectl top nodes >/dev/null 2>&1; then
    kubectl top nodes
    break
  fi
  sleep 5
done
kubectl top nodes

echo "=== 3. Build & Tag V1 + V2 Images and Load into kind Cluster ==="
docker build -f Dockerfile -t "$IMAGE_V1" .
docker tag "$IMAGE_V1" "$IMAGE_V2"
kind load docker-image "$IMAGE_V1" --name predictiq-k8s
kind load docker-image "$IMAGE_V2" --name predictiq-k8s

echo "=== 4. Deploy PredictIQ (2 Replicas) + PostgreSQL 16 (pgvector) via Helm ==="
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
helm upgrade --install "$RELEASE" infrastructure/helm/predictiq \
  --namespace "$NS" \
  -f infrastructure/helm/predictiq/values-kind.yaml \
  --set backend.image="$IMAGE_V1" \
  --set secrets.secretKey="k8s_ci_verified_secret_key_min_32_characters_secure" \
  --wait --timeout 6m

echo "=== 5. Verify Cluster Objects, Resource Limits, Multi-Replica Endpoints & Live Pod Metrics ==="
kubectl get pods,svc,endpoints,ingress,pvc,hpa,pdb,networkpolicy,sa,role,rolebinding -n "$NS"
READY_EPS=$(kubectl get endpoints ${RELEASE}-app -n "$NS" -o jsonpath='{.subsets[0].addresses[*].ip}' | wc -w)
echo "Ready service endpoints across replicas: ${READY_EPS}"
test "${READY_EPS}" -ge 2

echo "Waiting for pod resource metrics..."
for i in $(seq 1 20); do
  if kubectl top pods -n "$NS" >/dev/null 2>&1; then
    kubectl top pods -n "$NS"
    break
  fi
  sleep 5
done
kubectl top pods -n "$NS"

echo "=== 6. Verify API, DB, Frontend SPA, Multi-Replica Serving, ML Churn+SHAP & Prometheus ==="
kubectl port-forward -n "$NS" svc/${RELEASE}-app 18080:80 >/tmp/k8s_pf.log 2>&1 &
PF_PID=$!
sleep 4

curl -fsS http://127.0.0.1:18080/api/v1/health && echo ""
curl -fsS http://127.0.0.1:18080/api/v1/health/live && echo ""
curl -fsS http://127.0.0.1:18080/api/v1/health/ready && echo ""
curl -fsS http://127.0.0.1:18080/api/v1/health/startup && echo ""
curl -fsS http://127.0.0.1:18080/ | grep -qi "PredictIQ"
echo "Frontend SPA root HTTP 200 verified."

DEMO_TOKEN=$(curl -fsS -X POST http://127.0.0.1:18080/api/v1/auth/demo | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
curl -fsS -H "Authorization: Bearer ${DEMO_TOKEN}" http://127.0.0.1:18080/api/v1/analytics/executive | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['kpis']['total_revenue'] > 0; print('K8s Postgres Star Schema total_revenue:', d['kpis']['total_revenue'])"
curl -fsS -X POST -H "Authorization: Bearer ${DEMO_TOKEN}" -H "Content-Type: application/json" \
  -d '{"contract_type":"Month-to-Month","tenure_months":4,"monthly_charges":185.0,"support_tickets":5,"login_frequency_30d":3,"payment_delay_days":10,"auto_pay":false}' \
  http://127.0.0.1:18080/api/v1/predictions/churn/single | python3 -c "import sys,json; d=json.load(sys.stdin); assert len(d['top_shap_drivers']) >= 1; print('K8s ML Churn + SHAP verified:', d['churn_probability_pct'], '% confidence=', d['confidence_score'])"
curl -fsS http://127.0.0.1:18080/api/v1/metrics | grep -q "predictiq_http_requests_total"
echo "K8s Prometheus /metrics verified."

# Verify both individual app pods directly serve healthy responses
for POD in $(kubectl get pods -n "$NS" -l app=${RELEASE}-app -o jsonpath='{.items[*].metadata.name}'); do
  kubectl exec -n "$NS" "$POD" -- curl -fsS http://127.0.0.1:10000/api/v1/health/ready >/dev/null
  echo "Direct replica health verified on pod: ${POD}"
done

echo "=== 7. Real Calico NetworkPolicy Enforcement Test (Deny Unauthorized -> Postgres, Allow App -> Postgres) ==="
# Authorized app pod MUST reach Postgres TCP 5432
APP_POD=$(kubectl get pods -n "$NS" -l app=${RELEASE}-app -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n "$NS" "$APP_POD" -- python3 -c "import socket; s=socket.create_connection(('${RELEASE}-postgres', 5432), timeout=5); s.close(); print('NETPOL_ALLOW_APP_OK')"

# Unauthorized pod (label app=unauthorized-probe) MUST BE BLOCKED from Postgres TCP 5432
set +e
kubectl run netpol-denied-probe -n "$NS" --image="$IMAGE_V1" --image-pull-policy=Never --restart=Never \
  --labels="app=unauthorized-probe" --attach=true --rm -- \
  python3 -c "import socket,sys
try:
    s=socket.create_connection(('${RELEASE}-postgres', 5432), timeout=4)
    s.close()
    print('NETPOL_FAIL_UNEXPECTED_ALLOW')
    sys.exit(1)
except Exception as e:
    print('NETPOL_DENY_ENFORCED:', type(e).__name__, e)
    sys.exit(0)
"
NETPOL_RC=$?
set -e
echo "NetworkPolicy negative test exit code: ${NETPOL_RC}"
test "${NETPOL_RC}" -eq 0

echo "=== 8. Real HPA Scale-Out AND Scale-In Verification (metrics-server + CPU Load) ==="
kubectl get hpa -n "$NS"
BASE_REPLICAS=$(kubectl get deployment ${RELEASE}-app -n "$NS" -o jsonpath='{.spec.replicas}')
echo "Baseline replicas before HPA load: ${BASE_REPLICAS}"

# Spawn in-cluster parallel load generator driving real un-rate-limited BI SQL + PDF + ZIP CPU load across replicas
kubectl run hpa-loadgen -n "$NS" --image="$IMAGE_V1" --image-pull-policy=Never --restart=Never -- \
  python3 -c "import concurrent.futures, urllib.request, time
hdr={'Authorization':'Bearer ${DEMO_TOKEN}'}
urls=[
    'http://${RELEASE}-app/api/v1/reports/powerbi-bundle?export_format=zip',
    'http://${RELEASE}-app/api/v1/reports/export?report_type=executive_summary&export_format=pdf',
    'http://${RELEASE}-app/api/v1/analytics/sales',
]
def hammer(idx):
    i=idx
    while True:
        u=urls[i % len(urls)]
        i+=1
        try:
            req=urllib.request.Request(u, headers=hdr, method='GET')
            with urllib.request.urlopen(req, timeout=20) as r:
                r.read()
        except Exception:
            time.sleep(0.05)
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
    for w in range(6):
        ex.submit(hammer, w)
    time.sleep(160)
"

PEAK_REPLICAS=$BASE_REPLICAS
for i in $(seq 1 20); do
  sleep 8
  CUR=$(kubectl get hpa ${RELEASE}-hpa -n "$NS" -o jsonpath='{.status.desiredReplicas}')
  echo "[HPA scale-out poll ${i}] desired=${CUR} $(kubectl get hpa ${RELEASE}-hpa -n "$NS" --no-headers)"
  if [ -n "${CUR}" ] && [ "${CUR}" -gt "${PEAK_REPLICAS}" ]; then
    PEAK_REPLICAS="${CUR}"
  fi
  if [ "${PEAK_REPLICAS}" -gt "${BASE_REPLICAS}" ]; then
    break
  fi
done
echo "Peak desired replicas achieved during HPA scale-out: ${PEAK_REPLICAS} (baseline=${BASE_REPLICAS})"
test "${PEAK_REPLICAS}" -gt "${BASE_REPLICAS}"
kubectl rollout status deployment/${RELEASE}-app -n "$NS" --timeout=180s
kubectl top pods -n "$NS"
kubectl get pods -n "$NS" -l app=${RELEASE}-app

echo "Stopping load generator and verifying HPA Scale-In..."
kubectl delete pod hpa-loadgen -n "$NS" --ignore-not-found --wait=true
SCALED_IN_REPLICAS=$PEAK_REPLICAS
for i in $(seq 1 25); do
  sleep 8
  CUR=$(kubectl get hpa ${RELEASE}-hpa -n "$NS" -o jsonpath='{.status.desiredReplicas}')
  echo "[HPA scale-in poll ${i}] desired=${CUR} $(kubectl get hpa ${RELEASE}-hpa -n "$NS" --no-headers)"
  if [ -n "${CUR}" ] && [ "${CUR}" -lt "${PEAK_REPLICAS}" ]; then
    SCALED_IN_REPLICAS="${CUR}"
    break
  fi
done
echo "Replicas after HPA scale-in: ${SCALED_IN_REPLICAS} (peak=${PEAK_REPLICAS})"
test "${SCALED_IN_REPLICAS}" -lt "${PEAK_REPLICAS}"

echo "=== 9. Pod Restart Recovery Verification ==="
FIRST_POD=$(kubectl get pods -n "$NS" -l app=${RELEASE}-app -o jsonpath='{.items[0].metadata.name}')
kubectl delete pod "$FIRST_POD" -n "$NS"
kubectl rollout status deployment/${RELEASE}-app -n "$NS" --timeout=180s
kubectl get pods -n "$NS" -l app=${RELEASE}-app

echo "=== 10. Rolling Update (V1 -> V2) Verification ==="
helm upgrade "$RELEASE" infrastructure/helm/predictiq \
  --namespace "$NS" \
  -f infrastructure/helm/predictiq/values-kind.yaml \
  --set backend.image="$IMAGE_V2" \
  --set secrets.secretKey="k8s_ci_verified_secret_key_min_32_characters_secure" \
  --wait --timeout 5m
kubectl rollout history deployment/${RELEASE}-app -n "$NS"

echo "=== 11. Deployment Rollback (V2 -> V1) Verification ==="
helm rollback "$RELEASE" 1 --namespace "$NS" --wait --timeout 5m
kubectl rollout status deployment/${RELEASE}-app -n "$NS" --timeout=180s
helm history "$RELEASE" --namespace "$NS"
echo "=== KUBERNETES AUTOSCALING, NETWORKPOLICY & LIFECYCLE VERIFICATION COMPLETE ==="
