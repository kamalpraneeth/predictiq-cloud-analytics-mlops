#!/usr/bin/env bash
# End-to-end real Kubernetes (kind) + Helm deployment, inference, self-healing, rolling update & rollback test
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
    kubectl get all,pvc,events -n "$NS" || true
    kubectl logs -l app=${RELEASE}-app -n "$NS" --tail=80 || true
  fi
  if [ -n "$PF_PID" ]; then kill "$PF_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT

echo "=== 1. Helm Lint & Template Validation ==="
helm lint infrastructure/helm/predictiq
helm template "$RELEASE" infrastructure/helm/predictiq --namespace "$NS" -f infrastructure/helm/predictiq/values-kind.yaml >/dev/null

echo "=== 2. Build & Tag V1 + V2 Images and Load into kind Cluster ==="
docker build -f Dockerfile -t "$IMAGE_V1" .
docker tag "$IMAGE_V1" "$IMAGE_V2"
kind load docker-image "$IMAGE_V1" --name predictiq-k8s
kind load docker-image "$IMAGE_V2" --name predictiq-k8s

echo "=== 3. Deploy PredictIQ + PostgreSQL 16 (pgvector) via Helm ==="
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
helm upgrade --install "$RELEASE" infrastructure/helm/predictiq \
  --namespace "$NS" \
  -f infrastructure/helm/predictiq/values-kind.yaml \
  --set backend.image="$IMAGE_V1" \
  --set secrets.secretKey="k8s_ci_verified_secret_key_min_32_characters_secure" \
  --wait --timeout 6m

echo "=== 4. Inspect Cluster Resources (Pods, Services, Ingress, PVC, HPA, PDB, NetPol, RBAC) ==="
kubectl get pods,svc,ingress,pvc,hpa,pdb,networkpolicy,sa,role,rolebinding -n "$NS"

echo "=== 5. Verify API, DB Connectivity, Frontend HTML, ML Churn SHAP & RAG via Port-Forward ==="
kubectl port-forward -n "$NS" svc/${RELEASE}-app 18080:80 >/tmp/k8s_pf.log 2>&1 &
PF_PID=$!
sleep 4

curl -fsS http://127.0.0.1:18080/api/v1/health
echo ""
curl -fsS http://127.0.0.1:18080/api/v1/health/live
echo ""
curl -fsS http://127.0.0.1:18080/api/v1/health/ready
echo ""
curl -fsS http://127.0.0.1:18080/api/v1/health/startup
echo ""
curl -fsS http://127.0.0.1:18080/ | grep -qi "PredictIQ"
echo "Frontend SPA root HTTP 200 verified."

DEMO_TOKEN=$(curl -fsS -X POST http://127.0.0.1:18080/api/v1/auth/demo | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
curl -fsS -H "Authorization: Bearer ${DEMO_TOKEN}" http://127.0.0.1:18080/api/v1/analytics/executive | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['kpis']['total_revenue'] > 0; print('K8s Postgres Star Schema total_revenue:', d['kpis']['total_revenue'])"
curl -fsS -X POST -H "Authorization: Bearer ${DEMO_TOKEN}" -H "Content-Type: application/json" \
  -d '{"contract_type":"Month-to-Month","tenure_months":4,"monthly_charges":185.0,"support_tickets":5,"login_frequency_30d":3,"payment_delay_days":10,"auto_pay":false}' \
  http://127.0.0.1:18080/api/v1/predictions/churn/single | python3 -c "import sys,json; d=json.load(sys.stdin); assert len(d['top_shap_drivers']) >= 1; print('K8s ML Churn + SHAP verified:', d['churn_probability_pct'], '% confidence=', d['confidence_score'])"
curl -fsS http://127.0.0.1:18080/api/v1/metrics | grep -q "predictiq_http_requests_total"
echo "K8s Prometheus /metrics verified."

echo "=== 6. Pod Restart Recovery Verification ==="
FIRST_POD=$(kubectl get pods -n "$NS" -l app=${RELEASE}-app -o jsonpath='{.items[0].metadata.name}')
kubectl delete pod "$FIRST_POD" -n "$NS"
kubectl rollout status deployment/${RELEASE}-app -n "$NS" --timeout=180s
kubectl get pods -n "$NS" -l app=${RELEASE}-app

echo "=== 7. Rolling Update (V1 -> V2) Verification ==="
helm upgrade "$RELEASE" infrastructure/helm/predictiq \
  --namespace "$NS" \
  -f infrastructure/helm/predictiq/values-kind.yaml \
  --set backend.image="$IMAGE_V2" \
  --set secrets.secretKey="k8s_ci_verified_secret_key_min_32_characters_secure" \
  --wait --timeout 5m
kubectl rollout history deployment/${RELEASE}-app -n "$NS"

echo "=== 8. Deployment Rollback (V2 -> V1) Verification ==="
helm rollback "$RELEASE" 1 --namespace "$NS" --wait --timeout 5m
kubectl rollout status deployment/${RELEASE}-app -n "$NS" --timeout=180s
helm history "$RELEASE" --namespace "$NS"
echo "=== KUBERNETES VERIFICATION COMPLETE ==="
