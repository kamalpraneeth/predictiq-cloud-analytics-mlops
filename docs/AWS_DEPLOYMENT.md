# PredictIQ Optional AWS Cloud Deployment Guide

> [!WARNING]
> Provisioning AWS EC2, Amazon RDS, and NAT/Elastic IPs may incur real AWS charges beyond AWS Free Tier limits. PredictIQ has **NOT** created any live AWS resources during local verification. Never run `terraform apply` unless you intend to provision cloud resources, and run `terraform destroy` immediately after cloud demos.

## 1. Architecture Overview

PredictIQ decouples local execution from cloud deployment via environment-driven adapters:
- **Compute (`infrastructure/terraform/ec2.tf`)**: Ubuntu 22.04 LTS EC2 (`t3.medium`), IMDSv2 enforced (`http_tokens = "required"`), encrypted gp3 EBS root volume, Docker Compose stack running Nginx + React SPA (`:80`), FastAPI API (`:8000`), and MLflow server (`:5000`).
- **Object Storage (`infrastructure/terraform/s3.tf`)**: Private S3 bucket (`AES256` encryption, versioning enabled, public access blocked). Enabled by setting `STORAGE_BACKEND=s3` and `AWS_S3_BUCKET=<bucket_name>`.
- **Database (`infrastructure/terraform/rds.tf`)**: Optional Amazon RDS PostgreSQL 16.4 (`create_rds = true`) placed in private subnets (`vpc.tf`) with ingress on port `5432` restricted strictly to the EC2 Security Group (`security_groups.tf`).
- **IAM & Telemetry (`iam.tf`, `cloudwatch.tf`)**: Least-privilege EC2 Instance Profile scoped strictly to the PredictIQ S3 bucket and CloudWatch log group `/predictiq/<env>/application`.

---

## 2. Step-by-Step Terraform Provisioning (Operator Reference)

```bash
cd infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars: set allowed_admin_cidr = "<YOUR_PUBLIC_IP>/32"

export TF_VAR_db_password="<STRONG_PASSWORD_IF_RDS_ENABLED>"
terraform init
terraform fmt -check
terraform validate
terraform plan -out=tfplan
# Deploy only when authorized:
# terraform apply tfplan
```

---

## 3. Automated EC2 Deployment Script

After provisioning EC2, SSH into the host (or run `scripts/deploy_ec2.sh`):

```bash
export GIT_REPO_URL="https://github.com/<your-org>/predictiq-cloud-analytics-mlops.git"
bash scripts/deploy_ec2.sh
```

The deployment script (`scripts/deploy_ec2.sh`):
1. Clones or pulls the repository into `/opt/predictiq`.
2. Creates `.env` with `chmod 600` using a freshly generated 64-hex `SECRET_KEY` if missing.
3. Builds and starts production containers (`docker compose up -d --build`).
4. Applies Alembic migrations (`alembic upgrade head`).
5. Verifies `/api/v1/health` responds `200 OK`.

---

## 4. Cleanup / Zero Ongoing Billing

```bash
cd infrastructure/terraform
terraform destroy
```

---

## 5. Kubernetes Manifests (Optional EKS / k3s / Minikube)

Kubernetes deployment definitions live under `infrastructure/kubernetes/`:
- `namespace.yaml` (`predictiq`)
- `configmap.yaml` & `secret.example.yaml` (never commit populated secrets)
- `backend-deployment.yaml` (FastAPI liveness/readiness probes on `/api/v1/health` & `/api/v1/health/ready`, Prometheus scrape annotations on `/api/v1/metrics`)
- `frontend-deployment.yaml` & `services.yaml`
