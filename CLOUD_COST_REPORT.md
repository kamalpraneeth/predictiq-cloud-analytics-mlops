# PredictIQ — Cloud Cost Report & Free-Tier Eligibility Analysis

**Prepared Date:** 2026-12-06  
**Active Production Monthly Cost:** **$0.00 / month** (Zero credit card entered)  
**Target Environment Evaluated:** Render Free + Neon Free (Production) vs. Optional AWS Validation Environment (`infrastructure/terraform/`)

---

## 1. Executive Cost Summary

| Platform / Stack | Purpose | Recurring Monthly Cost | Credit Card Required | Free-Tier Constraints & Expiration |
| :--- | :--- | :---: | :---: | :--- |
| **Render Free Web Service** (`predictiq-cloud-analytics`, `ohio`) | Live Production FastAPI + React SPA + ML/SHAP Docker host | **$0.00** | No | 512 MB RAM, 0.1 shared vCPU, 750 free instance-hours/mo, spins down after 15 min idle (~30–60s cold start), ephemeral container disk |
| **Neon Free PostgreSQL 16 + `pgvector` + Object Storage** (`predictiq`, `aws-us-east-2`) | Live Production Star Schema Warehouse, MLOps metadata, `pgvector 0.8.7`, S3-compatible bucket `predictiq-storage` | **$0.00** | No | Non-expiring free tier: 100 CU-hours/mo compute, 0.5–1 GB Postgres storage, 5 GB Object Storage (0 per-op fees), 5 GB/mo public egress, up to 10 branches |
| **GitHub Actions (Public Repo)** | CI/CD, DVC MLOps scheduled retraining, Real Ollama + `pgvector` RAG eval, LocalStack AWS emulation, `kind` K8s + Helm, Prometheus/Grafana verification, Trivy/Gitleaks/SBOM | **$0.00** | No | Unlimited standard `ubuntu-latest` minutes for public repositories |
| **Microsoft Power BI Desktop Free** | Local semantic modeling, VertiPaq refresh, `.pbix` compilation | **$0.00** | No | Local desktop authoring free; Power BI Service cloud publishing/embedding requires paid Pro/Fabric capacity (explicitly **not** claimed) |
| **Optional AWS Environment** (`infrastructure/terraform/`) | Optional Enterprise Cloud Validation (`us-east-1`) | **Est. $14.95–$54.17 / mo** (if left running 24/7 after free credits expire) | Yes | **NOT provisioned** (`terraform apply` intentionally omitted under zero-investment constraint) |

---

## 2. Official AWS Pricing & Free-Tier Analysis (2025/2026 Policy)

> [!WARNING]
> **Never assume AWS resources are permanently free.** Effective under AWS's modern credit-based Free Plan framework (replacing legacy isolated 12-month service clocks), new AWS accounts receive **$100 in sign-up credits** (plus up to **$100 earnable** via guided onboarding activities, up to $200 total) valid for **up to 6 months** or until exhausted. Existing accounts outside the introductory window incur standard On-Demand charges immediately.

### Potentially Chargeable Resources Defined in `infrastructure/terraform/` (`us-east-1` On-Demand Rates)

| Terraform File & Resource | Configuration | Official On-Demand Rate (`us-east-1`) | Est. 730 hr/mo Cost | Short 2-Hour Validation Run | Chargeable Risk? |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `ec2.tf` — `aws_instance.predictiq_app` | `t3.micro` (default) · 2 vCPU, 1 GiB RAM | `$0.0104 / hr` | **$7.59** | ~$0.02 | **Yes** (consumes credits / billed after credits) |
| `ec2.tf` — `aws_instance.predictiq_app` | `t3.medium` (full 6-container Compose) · 2 vCPU, 4 GiB RAM | `$0.0416 / hr` | **$30.37** | ~$0.08 | **Yes** (not eligible for legacy micro tiers; consumes credits) |
| `ec2.tf` — EBS `root_block_device` | `30 GB gp3` encrypted | `$0.08 / GB-mo` | **$2.40** | <$0.01 | **Yes** |
| `vpc.tf` — Public IPv4 Address | 1 in-use public IPv4 on `public_a` EC2 | **`$0.005 / IP-hr`** | **$3.65** | ~$0.01 | **Yes** (AWS charges all public IPv4 addresses since Feb 2024) |
| `rds.tf` — `aws_db_instance.postgres` (`create_rds = true`) | `db.t3.micro` Single-AZ + 20 GB gp2/gp3 | `$0.017 / hr` + `$0.115 / GB-mo` | **$14.71** | ~$0.04 | **Yes** (disabled by default: `create_rds = false`) |
| `s3.tf` — `aws_s3_bucket.artifacts` | Private S3 Standard (< 1 GB datasets/models) | `$0.023 / GB-mo` + `$0.005 / 1k PUT` | **~$0.05** | <$0.01 | Low (lifecycle rule expires `exports/` after 30 days) |
| `cloudwatch.tf` — Log Group & 2 Alarms | 14-day retention + 2 metric alarms | `$0.50 / GB` ingested; first 10 alarms free | **~$0.25** | <$0.01 | Low (first 10 CloudWatch alarms Always Free) |
| `ssm.tf` — Standard Parameters & Session Manager | 3 Standard SSM parameters | Standard parameters Always Free | **$0.00** | **$0.00** | No (keep `tier = Standard`, never `Advanced`) |
| `budgets.tf` — `aws_budgets_budget.monthly_cost_guard` | 1 Monthly Cost Budget (`$1.00` alert) | First 2 budgets Always Free | **$0.00** | **$0.00** | No (cost-control guardrail) |

### Estimated Monthly Totals (If Deployed Live on AWS Without Credits)
- **Minimal AWS Validation Stack (`t3.micro`, `create_rds=false` using Neon DB):** **~$13.94 / month** (~$0.04 for a 2-hour test followed by `terraform destroy`).
- **Full AWS Stack (`t3.medium`, `create_rds=true` RDS `db.t3.micro`):** **~$51.43 / month** (~$0.14 for a 2-hour test followed by `terraform destroy`).

---

## 3. Built-In Cost Controls & Approval Gate

1. **Zero Unauthorized Spend:** No live AWS credentials exist on the development host (`~/.aws/credentials` absent), and `terraform apply` against live AWS is strictly gated behind explicit user approval.
2. **AWS Budgets Guardrail (`infrastructure/terraform/budgets.tf`):** Automatically creates a `$1.00/month` cost alert triggering email notifications at 80% actual and 100% forecasted spend.
3. **S3 Lifecycle Governance (`infrastructure/terraform/s3.tf`):** Automatically expires `exports/` objects after 30 days and aborts incomplete multipart uploads after 7 days.
4. **RDS Opt-In Default (`create_rds = false`):** Prevents accidental 24/7 RDS instance billing unless explicitly enabled.
5. **No NAT Gateway:** Avoids the ~$32.85/month NAT Gateway flat hourly fee by placing EC2 in a public subnet with strict Security Group CIDR lockdown and SSM Session Manager (`enable_ssh = false`).
6. **Zero-Cost AWS Verification:** Full AWS S3, IAM, SSM Parameter Store, CloudWatch Logs, and VPC/Security Group workflows are continuously verified via **LocalStack (`Emulated and verified`)** at **$0.00**.
