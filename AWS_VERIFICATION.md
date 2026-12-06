# PredictIQ AWS Cloud Infrastructure & Verification Report

**Release Version:** `2.0.0` (Phase 18 Real AWS Cloud Deployment & Verification Complete)  
**Verification Date:** `2026-12-06`  
**Zero-Investment Policy Compliance:** Strict **`₹0.00`** personal expenditure. Provisioned, verified end-to-end, and cleanly destroyed on an active **AWS Free Account Plan** (`accountPlanType: "FREE"`, `accountPlanStatus: "ACTIVE"`, account `****1340`, `us-east-1`, expiring `2027-01-24`).  
**Machine-Readable Evidence Artifacts:**
- Real AWS 11-Service Infrastructure Verification: [`docs/aws_live_verification.json`](docs/aws_live_verification.json) (**`11 / 11` passed**)
- Real AWS Full-Stack Application & Playwright E2E Verification: [`docs/aws_app_live_eval.json`](docs/aws_app_live_eval.json) (**`all_passed: true`**)
- Real AWS Post-Destroy Zero-Orphan Audit: [`docs/aws_cleanup_verification.json`](docs/aws_cleanup_verification.json) (**`zero_orphaned_predictiq_resources: true`**)
- LocalStack Continuous CI Emulation: `scripts/verify_aws_localstack.py` (`Enterprise Verification` workflow)

---

## 1. Honest Execution Scope Distinction

| Category | Environment | Verification Status | Exact Classification |
| :--- | :--- | :--- | :--- |
| **Real AWS Provisioning & Lifecycle (`terraform apply` + `destroy`)** | **Real AWS Free Plan (`us-east-1`, `****1340`)** via least-privilege assumed role `predictiq-phase18-deployer-role` | `39` real AWS resources created (`0` errors), verified end-to-end across **10 AWS services** (`EC2`, `RDS PG 16.11`, `S3`, `ECR`, `Lambda`, `VPC`, `IAM`, `SSM`, `CloudWatch`, `Budgets`), then destroyed cleanly (`39 destroyed`, `0` orphans) | **Implemented and verified live on real AWS** (ephemeral verification stack — destroyed post-verification to preserve Free Plan credits) |
| **Live Full-Stack PredictIQ App on AWS (`EC2 + ECR + RDS + S3`)** | **Real AWS EC2 `t3.micro` + Amazon RDS PG `16.11` (`pgvector 0.8.0`) + Amazon S3 + Amazon ECR** | `17/17` SPA routes `200`, `32/32` sustained load (`313.4 MB` RSS), **`16/16` Playwright Chromium E2E routes (`0` errors)**, `63` S3 objects (`45` MLflow artifacts persisted via IMDSv2 IAM Role), `$8,408,516.00` Executive revenue from RDS | **Implemented and verified live on real AWS** |
| **Terraform IaC Validation & Security Scan (`infrastructure/terraform/`)** | Local (`Terraform 1.11.2`) + GitHub Actions CI (`Trivy v0.36.0`) | `terraform fmt -check -recursive`, `init`, `validate` passed (`exit 0`); Trivy IaC `0 CRITICAL` | **Implemented and verified in CI & live** |
| **Continuous CI AWS Emulation (`localstack/localstack:3.8`)** | GitHub Actions CI (`scripts/verify_aws_localstack.py`) | Continuous zero-cost CI regression testing for S3/IAM/SSM/CloudWatch/VPC + S3 MLflow without AWS credentials in GitHub | **Emulated and verified** (retained for CI regression) |
| **Permanent `$0/month` Public Demo Production** | **Render Free + Neon Free PostgreSQL 16 + Neon S3 `predictiq-storage` + Groq Free** | Preserved 100% untouched throughout Phase 18 (`https://predictiq-cloud-analytics.onrender.com`, `ready`, `connected`) | **Implemented and verified live** |

---

## 2. Live Real AWS Service-by-Service Verification Results (`2026-12-06`)

All checks executed through authenticated AWS APIs using temporary least-privilege STS credentials (`arn:aws:sts::****1340:assumed-role/predictiq-phase18-deployer-role/predictiq-phase18-tf`, `uses_root: false`) — **zero permanent root access keys created**.

| AWS Service | Provisioned Real Resources (Redacted) | Live Verification Evidence (`docs/aws_live_verification.json` & `docs/aws_app_live_eval.json`) | Status |
| :--- | :--- | :--- | :--- |
| **AWS IAM & STS** | `predictiq-phase18-deployer-role`, `predictiq-verify-ec2-role`, `predictiq-verify-lambda-audit-role`, `predictiq-verify-ec2-profile` | Confirmed non-root assumed-role execution; **live explicit-deny guardrails verified** (`organizations:DescribeOrganization` -> `AccessDeniedException`, `eks:ListClusters` -> `AccessDeniedException`); caught and fixed real AWS `ssm:GetParametersByPath` path-ARN requirement in `ssm.tf` (uncaught by LocalStack) | **Verified Live** |
| **Amazon VPC & Security Groups** | `vpc-006b6ea887b1f66d5` (`10.42.0.0/16`), `1` public + `2` private subnets across 2 AZs, `igw-0e761814ae2695711`, `app_sg`, `rds_sg` | **`0` NAT Gateways** (avoids `$32.85/mo`); SSH port `22` closed (`enable_ssh = false`); `0.0.0.0/0` ingress blocked (strictly `/32` CIDR); RDS `5432` restricted strictly to `app_sg`; all 4 lifecycle tags (`Project`, `Owner`, `Purpose`, `ExpirationDate=2027-01-15`) verified | **Verified Live** |
| **Amazon EC2** | `i-0b3032142bd98ea63` (`t3.micro`, official Ubuntu 24.04 LTS `ami-0f3cf53976cd62294`) | Running with **IMDSv2 required** (`HttpTokens = required`, hop limit `2` for keyless Docker S3 access), `20 GB` encrypted `gp3` root volume (`delete_on_termination = true`), `2 GB` swapfile, served PredictIQ container (`313.4 MB` RSS), `32/32` load + `16/16` Playwright E2E (`0` errors) | **Verified Live** |
| **Amazon RDS PostgreSQL** | `predictiq-verify-pg` (`db.t3.micro`, Single-AZ, `20 GB` encrypted `gp3`, `publicly_accessible = false`) | Connected privately over VPC `5432` (`sslmode=require`); verified **PostgreSQL `16.11`**, enabled native **`pgvector 0.8.0`**, created separate `mlflow` DB, served Executive KPI revenue **`$8,408,516.00`** and **`4,364`** orders live | **Verified Live** |
| **Amazon S3** | `predictiq-verify-artifacts-20261206182101894900000001` | Versioning `Enabled`, `AES256` SSE, all 4 `PublicAccessBlock` flags `true`, **TLS-only policy enforced (`HTTP 403` on plain HTTP)**, `63` live objects (`45` MLflow artifacts + model `.joblib`/cards, `1` Lambda receipt, `1` dataset), byte-exact SHA-256 verified | **Verified Live** |
| **Amazon ECR** | `predictiq-verify-app` (`IMMUTABLE` tags, `scan_on_push = true`, `AES256`, max-2 lifecycle) | Built `v2.0.0-p18` (`1,029.14 MB` compressed, `sha256:96e3765c3c01...`) on EC2, pushed to ECR via EC2 IAM Role, deleted locally (`docker rmi`), pulled fresh from ECR (`docker pull`), and launched live | **Verified Live** |
| **AWS Lambda** | `predictiq-verify-dataset-audit` (`python3.12`, `256 MB`, X-Ray `Active`) | Invoked live against real S3 CSV (`datasets/tenant_a/phase18_sales_verify.csv`): `HTTP 200`, SHA-256 exact match, `quality_score = 100.0%`, `row_count = 3`, `revenue_total = 7461.0`, wrote encrypted S3 receipt (`audit-reports/tenant_a/6949291e1399.json`), emitted `2` CloudWatch custom metrics; `2/2` unit tests added (`tests/test_aws_lambda_audit.py`) | **Verified Live** |
| **AWS Systems Manager (SSM)** | `5` Standard parameters (`/predictiq/verify/*`) + Managed Instance `i-0b3032142bd98ea63` | SSM Agent `3.3.4793.0` **`Online`** on Ubuntu 24.04; zero-SSH remote deployment & DB setup executed exclusively via `AWS-RunShellScript`; all 5 Standard parameters verified from both deployer and EC2 IAM Instance Profile | **Verified Live** |
| **Amazon CloudWatch** | `/aws/predictiq/verify/application`, `/aws/lambda/predictiq-verify-dataset-audit`, `3` Metric Alarms | Verified live app log stream (`1`), Lambda log streams (`2`), `3` active alarms (`ec2-high-cpu`, `ec2-status-failed`, `lambda-audit-errors`), and live custom metrics (`PredictIQ/Serverless` & `PredictIQ/Application`) | **Verified Live** |
| **AWS Budgets** | `predictiq-verify-monthly-cost-guard` (`$10.00 / MONTHLY`) | Verified live via `budgets:DescribeBudget` (`80%` actual & `100%` forecasted alert notifications; within Always Free 2-budget tier) | **Verified Live** |

---

## 3. Real-World Cloud Fixes Discovered During Live AWS Execution

Real AWS deployment surfaced three genuine production issues that LocalStack emulation did not detect, all fixed permanently in repository source:
1. **`infrastructure/terraform/ssm.tf` (`ssm:GetParametersByPath` IAM ARN):** Real AWS requires authorizing BOTH `parameter/<project>/<env>` AND `parameter/<project>/<env>/*` for `GetParametersByPath`; fixed and verified live.
2. **`infrastructure/terraform/ec2.tf` (Ubuntu 24.04 `noble` AWS CLI v2):** Ubuntu 24.04 removed the legacy `awscli` apt package; updated `user_data` to install official AWS CLI v2 (`awscli-exe-linux-x86_64.zip`).
3. **`Dockerfile` (`t3.micro` 1 GB RAM Stage 1 Node Heap):** Added `ENV NODE_OPTIONS="--max-old-space-size=1536"` before `RUN npm run build` so Vite builds reliably on 1 GB Free-Tier hosts paired with swapfile.

---

## 4. Reproducible Cleanup & Zero-Orphan Verification (`docs/aws_cleanup_verification.json`)

Immediately after capturing all live evidence:
- Executed `terraform destroy -auto-approve` -> **`Destroy complete! Resources: 39 destroyed.`** (`2m 24s`).
- Deleted ephemeral IAM bootstrap user/key and temporary deployer role, removed local `~/.aws/credentials`, and verified via `scripts/verify_aws_cleanup.py`:
  - **`zero_orphaned_predictiq_resources: true`** (`0` active EC2, `0` PredictIQ VPCs, `0` EBS volumes, `0` snapshots, `0` Elastic IPs, `0` RDS instances, `0` S3 buckets, `0` ECR repos, `0` Lambda functions, `0` CloudWatch log groups/alarms, `0` SSM parameters, `0` PredictIQ IAM users/roles, `0` PredictIQ budgets).
  - Unrelated existing AWS resources preserved untouched (`default VPC = 1`, existing AWS Glue catalog requests untouched).
  - Account remains on **`FREE` / `ACTIVE`** plan (`expiration_date: 2027-01-24`). See [CLOUD_COST_REPORT.md](CLOUD_COST_REPORT.md) and [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md).
