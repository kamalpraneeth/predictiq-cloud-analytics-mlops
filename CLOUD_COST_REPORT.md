# PredictIQ — Cloud Cost Report, Free-Plan Audit & Observed Credit Balance

**Prepared Date:** `2026-12-06` (Phase 18 Real AWS Live Verification & Cleanup)  
**Total Personal Out-of-Pocket Expenditure:** **`₹0.00` / `$0.00`** (Zero Paid Plan upgrades, zero paid subscriptions)  
**Permanent Production Monthly Cost:** **`$0.00 / month`** (Render Free + Neon Free + Groq Free)

---

## 1. Executive Cloud Cost Summary

| Platform / Stack | Purpose | Recurring Monthly Cost | Credit Card / Upgrade Risk | Observed Status (`2026-12-06`) |
| :--- | :--- | :---: | :---: | :--- |
| **Render Free Web Service** (`predictiq-cloud-analytics`, `ohio`) | Permanent Live FastAPI + React SPA + ML/SHAP Docker host | **$0.00** | No | **Live & Untouched** (`512 MB RAM`, 750 free hrs/mo, sleeps after 15m idle) |
| **Neon Free PostgreSQL 16 + `pgvector` + Object Storage** (`aws-us-east-2`) | Permanent Live Star Schema Warehouse, `mlflow` DB, `pgvector 0.8.7`, private bucket `predictiq-storage` | **$0.00** | No | **Live & Untouched** (100 CU-hrs/mo, 0.5–1 GB DB, 5 GB Object Storage) |
| **Groq Free Tier LLM** (`openai/gpt-oss-120b`) | Permanent Live Cloud Generative AI Inference | **$0.00** | No | **Live & Untouched** (rate-limited `8/min` per IP + `40/hr` global cap) |
| **GitHub Actions (Public Repo)** | CI/CD, DVC MLOps, Ollama+pgvector, LocalStack, `kind`+Calico+HPA, Prometheus/Grafana, Trivy/Gitleaks/SBOM | **$0.00** | No | **Active** (unlimited standard Linux minutes on public repos) |
| **Microsoft Power BI Desktop Free** | Local semantic modeling, VertiPaq refresh, `.pbix` compilation | **$0.00** | No | **Verified** (`543,970` B `.pbix`, `62` DAX measures) |
| **AWS Free Account Plan (`us-east-1`, `****1340`)** | Phase 18 Ephemeral Real AWS Verification (`39` Terraform resources across `10` services) | **$0.00 out-of-pocket** *(ephemeral ~1 hr run -> destroyed)* | **Free Plan Active — Never Upgraded** | **Provisioned, Verified Live & Destroyed Cleanly** (`0` orphaned resources) |

---

## 2. Observed AWS Free Plan Audit (Before, During & After Phase 18)

Measured directly via authenticated `aws freetier get-account-plan-state`:

| Checkpoint (`2026-12-06 UTC`) | Account Plan Type | Plan Status | Expiration Date | Remaining Credits (USD) | Out-of-Pocket Bill |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Pre-Provisioning Baseline (`18:13 UTC`)** | `FREE` | `ACTIVE` | `2027-01-24T18:30:10Z` (~49–51 days) | **`$99.999975`** | **`$0.00` (`₹0`)** |
| **During Live 39-Resource Verification (`19:19 UTC`)** | `FREE` | `ACTIVE` | `2027-01-24T18:30:10Z` | **`$159.999975`** *(+$60 onboarding credits)* | **`$0.00` (`₹0`)** |
| **Post-Destroy Zero-Orphan Cleanup (`19:26 UTC`)** | `FREE` | `ACTIVE` | `2027-01-24T18:30:10Z` | **`$179.999975`** *(+$80 total onboarding credits)* | **`$0.00` (`₹0`)** |

> [!NOTE]
> **Why Credits Increased & Delayed Usage Settlement Transparency:**
> 1. Under AWS's modern credit-based Free Account Plan, executing real workloads across **Amazon EC2, Amazon RDS, AWS Lambda, and AWS Budgets** automatically unlocked **$20 each (`+$80.00` total)** in earnable AWS Free Plan onboarding credits (`$99.999975 -> $179.999975`).
> 2. AWS credit-consumption settlement has a multi-hour reporting lag. Because all 39 temporary resources ran for **~1.05 hours (`18:21 UTC` to `19:25 UTC`)** and were completely destroyed with `0` orphans, the delayed credit deduction for the entire live verification run is estimated at **`~$0.05 – $0.08 USD`** (over **125x below** our `$10.00` credit target, leaving **~$179.92+** in remaining credits and **`₹0.00`** personal expenditure).
> 3. **Account Plan Expiration vs. Credit Expiration:** The Free Account Plan expires on **`2027-01-24`** (separate from promotional credit expiration on `2027-07-24`). Because all Phase 18 resources have already been destroyed (`zero_orphaned_predictiq_resources: true`), no active PredictIQ workloads remain running on AWS and the account will **not** be upgraded to a Paid Plan.

---

## 3. Resource-by-Resource On-Demand Cost & Credit Estimate (`us-east-1`)

| Terraform Module & Resource | Provisioned Spec (`environment=verify`) | Official `us-east-1` Rate | Est. 730 hr/mo If Left Running | Observed Phase 18 Runtime (~1.05 hr) | Est. Credit Used |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `ec2.tf` — `aws_instance.predictiq_app` | `t3.micro` (2 vCPU, 1 GiB RAM) | `$0.0104 / hr` | `$7.59` | `~63 min` (`2` billable hrs max) | `~$0.01–$0.02` |
| `ec2.tf` — Encrypted EBS `gp3` root volume | `20 GB gp3` (`delete_on_termination=true`) | `$0.08 / GB-mo` | `$1.60` | `~63 min` | `< $0.01` |
| `vpc.tf` — Ephemeral Public IPv4 on EC2 | `1` public IPv4 (avoids `$32.85/mo` NAT GW) | `$0.005 / IP-hr` | `$3.65` | `~63 min` | `~$0.01` |
| `rds.tf` — `aws_db_instance.postgres[0]` | `db.t3.micro` Single-AZ PG `16.11` + `20 GB gp3` | `$0.017 / hr` + `$0.115 / GB-mo` | `$14.71` | `~55 min` | `~$0.02` |
| `s3.tf` — `aws_s3_bucket.artifacts` | `63` objects (< 15 MB), SSE-AES256, Versioning | `$0.023 / GB-mo` + req fees | `~$0.05` | `~64 min` | `< $0.01` |
| `ecr.tf` — `aws_ecr_repository.app` | `1` image (`1,029 MB` compressed, max-2 policy) | `$0.10 / GB-mo` (500 MB free) | `~$0.05` | `~11 min` | `< $0.01` |
| `lambda.tf` — `predictiq-verify-dataset-audit` | Python `3.12`, `256 MB`, `2` invocations + X-Ray | Always Free (`1M` req, `400k GB-s`) | `$0.00` | `2` invocations | **`$0.00`** |
| `cloudwatch.tf` — 2 Log Groups + 3 Alarms + Metrics | `14d` retention, `3` alarms, `3` custom metrics | Always Free (`5 GB`, `10` alarms, `10` metrics) | `$0.00` | `~64 min` | **`$0.00`** |
| `ssm.tf` — 5 Standard Parameters + Run Command | Standard tier + `AmazonSSMManagedInstanceCore` | Always Free | `$0.00` | `~64 min` | **`$0.00`** |
| `iam.tf` & `budgets.tf` — Roles + `$10` Monthly Budget | `2` app roles + `1` cost budget (first 2 free) | Always Free | `$0.00` | `~64 min` | **`$0.00`** |
| **Total (Estimated Phase 18 Verification Stack)** | **39 resources across 10 AWS services** | **Zero NAT GW / ALB / EKS / KMS CMK** | **`~$27.65 / mo`** *(if kept 24/7)* | **`~64 min` total -> Destroyed** | **`~$0.05–$0.08`** *(well under `$10.00` cap)* |

---

## 4. Enforced Technical Cost & Plan Guardrails

1. **IAM Explicit-Deny Guardrail (Verified Live):** `predictiq-phase18-deployer-role` enforced explicit IAM `Deny` statements blocking `freetier:UpgradeAccountPlan`, `organizations:*`, `controltower:*`, `aws-marketplace:*`, `savingsplans:*`, `account:*`, `ec2:CreateNatGateway`, `elasticloadbalancing:*`, `eks:*`, non-micro/small EC2, and non-micro RDS.
2. **AWS Budgets Alert (`budgets.tf`):** Provisioned and verified `$10.00/mo` cost alerts at `80%` actual and `100%` forecasted spend (explicitly treated as an alerting guardrail, never as a hard spending cap).
3. **Mandatory Lifecycle Tags (`providers.tf`):** Every provisioned resource carried `Project`, `Owner`, `Purpose`, and `ExpirationDate = "2027-01-15"` (9 days ahead of Free Plan expiration).
4. **Immediate Verified Teardown:** Executed `terraform destroy` (`39 destroyed`) + `scripts/verify_aws_cleanup.py` (`zero_orphaned_predictiq_resources: true`) immediately after evidence capture, preserving Render + Neon + Groq as the permanent `$0.00/month` public demonstration environment.
