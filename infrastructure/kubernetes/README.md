# Kubernetes Deployment Manifests (Optional)

Local development runs directly with Python + Vite or Docker Compose; Kubernetes is **not required** for local execution.

## Validation
```bash
kubectl apply --dry-run=client -f infrastructure/kubernetes/
```
