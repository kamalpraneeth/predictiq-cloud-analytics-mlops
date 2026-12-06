# PredictIQ — AWS Cloud Deployment & Cleanup Operations Guide (Phase 18)

**Platform:** PredictIQ Enterprise Predictive Analytics & Cloud Intelligence Platform (`v2.0.0`)  
**Target Environment:** AWS Free Account Plan (`us-east-1`, isolated `verify` environment, synthetic data only)  
**Production Preservation Policy:** Render (`https://predictiq-cloud-analytics.onrender.com`), Neon PostgreSQL 16 + `pgvector` + Object Storage (`predictiq-storage`), and Groq Free Tier remain completely untouched as the permanent `$0/month` public demonstration environment.

---

## 1. Prerequisites & Cryptographic Tool Verification

1. **Official AWS CLI v2 (`>= 2.32.0` for browser-based `aws login`):**
   - Installer: `https://awscli.amazonaws.com/AWSCLIV2.msi`
   - Verify Authenticode signature (`Amazon Web Services, Inc.` / `DigiCert Trusted G4 Code Signing RSA4096 SHA384 2021 CA1`) before installing.
   - Verify CLI: `aws --version` (`aws-cli/2.43.3`).
2. **HashiCorp Terraform (`1.11.2`, matching CI):**
   - Verify official `SHA256SUMS` checksum before extracting.
   - Verify CLI: `terraform version`.

---

## 2. Zero-Root-Key Authentication & Least-Privilege Deployer Role

1. Authenticate interactively via browser without creating permanent root access keys:
   ```powershell
   aws login --profile predictiq-login --region us-east-1
   ```
2. Never run `terraform apply` directly as root. Provision a scoped least-privilege IAM Deployer Role (`predictiq-phase18-deployer-role`) with explicit IAM `Deny` guardrails blocking:
   - `freetier:UpgradeAccountPlan` (prevents accidental Free Plan -> Paid Plan conversion)
   - `organizations:*`, `controltower:*`, `aws-marketplace:*`, `savingsplans:*`, `account:*`, `support:*`
   - `ec2:CreateNatGateway`, `elasticloadbalancing:*`, `eks:*`, `ec2:Purchase*`, `rds:Purchase*`
   - Non-micro/small EC2 instance types (`ec2:InstanceType` condition) and non-micro RDS DB classes (`rds:DatabaseClass` condition)
3. Verify the active least-privilege assumed role before provisioning:
   ```powershell
   aws sts get-caller-identity --profile predictiq-tf
   aws freetier get-account-plan-state --profile predictiq-tf
   ```

---

## 3. Isolated Terraform Provisioning (`infrastructure/terraform/`)

Keep Terraform state (`*.tfstate`) and variable files (`*.tfvars`) strictly **outside** the Git repository in a user-only ACL-protected directory (for example, `C:\Users\<user>\.predictiq-secrets\`).

```powershell
$env:AWS_PROFILE = "predictiq-tf"
$env:AWS_REGION  = "us-east-1"
$env:TF_VAR_db_password = "<locally-generated-ephemeral-password>"

cd infrastructure/terraform
terraform fmt -check -recursive
terraform init
terraform validate
terraform plan -state="C:\Users\<user>\.predictiq-secrets\terraform-phase18.tfstate" `
  -var-file="C:\Users\<user>\.predictiq-secrets\phase18.tfvars" `
  -out="C:\Users\<user>\.predictiq-secrets\terraform-phase18.tfplan"

# Review every planned resource against Free Plan eligibility and credit target (<= $10.00)
terraform apply -state="C:\Users\<user>\.predictiq-secrets\terraform-phase18.tfstate" `
  "C:\Users\<user>\.predictiq-secrets\terraform-phase18.tfplan"
```

### Mandatory Lifecycle Governance Tags
Every Terraform-managed AWS resource receives automatic `default_tags`:
- `Project = "predictiq"`
- `Owner = "Batchu Kamal Praneeth"`
- `Purpose = "Phase18-AWS-Verification"`
- `Environment = "verify"`
- `ExpirationDate = "2027-01-15"` *(9 days ahead of the `2027-01-24` AWS Free plan expiration)*

---

## 4. Zero-SSH Deployment & Verification Workflow

- **No SSH port 22 (`enable_ssh = false`):** All EC2 administrative operations execute over TLS via **AWS Systems Manager (SSM) Session Manager / Run Command** using `AmazonSSMManagedInstanceCore`.
- **Zero Static AWS Keys in Container:** The PredictIQ Docker container authenticates to Amazon S3 and MLflow S3 artifact storage strictly via **EC2 IMDSv2 IAM Instance Profile** (`http_tokens = "required"`, `http_put_response_hop_limit = 2`).
- **Automated Live Verification:**
  ```powershell
  python scripts/verify_aws_live.py --profile predictiq-tf --region us-east-1 `
    --tf-outputs "C:\Users\<user>\.predictiq-secrets\terraform-phase18-outputs.json" `
    --output docs/aws_live_verification.json
  ```

---

## 5. Reproducible Cleanup Procedure (`terraform destroy`) & Orphan Verification

**Mandatory Cleanup Deadline:** On or before **`2027-01-15`** (and immediately following ephemeral verification runs to minimize Free Plan credit burn).

1. **Destroy all Terraform-managed resources:**
   ```powershell
   $env:AWS_PROFILE = "predictiq-tf"
   $env:AWS_REGION  = "us-east-1"
   $env:TF_VAR_db_password = "<ephemeral-password>"

   cd infrastructure/terraform
   terraform destroy -auto-approve `
     -state="C:\Users\<user>\.predictiq-secrets\terraform-phase18.tfstate" `
     -var-file="C:\Users\<user>\.predictiq-secrets\phase18.tfvars"
   ```
2. **Verify Zero Orphaned Provisioned Resources (never deleting unrelated existing resources such as default VPC or AWS Glue catalog usage):**
   ```powershell
   aws ec2 describe-instances --filters "Name=tag:Project,Values=predictiq" "Name=instance-state-name,Values=pending,running,stopping,stopped"
   aws ec2 describe-volumes --filters "Name=tag:Project,Values=predictiq"
   aws ec2 describe-snapshots --owner-ids self
   aws ec2 describe-addresses
   aws rds describe-db-instances
   aws s3api list-buckets --query "Buckets[?starts_with(Name, 'predictiq-')].Name"
   aws ecr describe-repositories --query "repositories[?starts_with(repositoryName, 'predictiq-')].repositoryName"
   aws lambda list-functions --query "Functions[?starts_with(FunctionName, 'predictiq-')].FunctionName"
   ```
3. **Revoke Ephemeral IAM Bootstrap Identity & Close CLI Session:**
   - Delete ephemeral non-root bootstrap IAM access key & user (`predictiq-phase18-bootstrap`) and temporary deployer role (`predictiq-phase18-deployer-role`), leaving **zero** active IAM access keys in the AWS account.
   - Run `aws logout --profile predictiq-login` when local AWS CLI work is finished.
4. **Confirm Post-Cleanup Account Plan & Remaining Credits:**
   ```powershell
   aws freetier get-account-plan-state --profile predictiq-login
   ```

---

## 6. Executed Phase 18 Verification & Cleanup Summary (`2026-12-06`)

| Milestone | Observed Result | Redacted Evidence Artifact |
| :--- | :--- | :--- |
| **Terraform Provisioning (`apply`)** | `39` resources added, `0` changed, `0` destroyed (`8m 59s` incl. RDS PG `16.11`) | `infrastructure/terraform/*.tf` |
| **Live AWS 11-Service API Verification** | **`11 / 11` passed** (`IAM/STS`, `Free Plan`, `VPC/SGs`, `S3` TLS-only `403`, `Lambda` SHA-256 `100%`, `SSM`, `EC2` IMDSv2, `ECR` `v2.0.0-p18`, `RDS PG 16.11` + `pgvector 0.8.0`, `CloudWatch`, `Budgets`) | [`docs/aws_live_verification.json`](aws_live_verification.json) |
| **Live AWS Application + Playwright E2E** | `17/17` SPA routes `200`, `32/32` sustained load (`313.4 MB` RSS), **`16/16` Playwright E2E routes (`0` errors)**, `63` S3 objects (`45` MLflow artifacts via IMDSv2) | [`docs/aws_app_live_eval.json`](aws_app_live_eval.json) |
| **Terraform Teardown (`destroy`) & Orphan Audit** | **`39` destroyed** (`2m 24s`); **`zero_orphaned_predictiq_resources: true`**; `0` active PredictIQ IAM users/keys/roles; default VPC & Glue preserved | [`docs/aws_cleanup_verification.json`](aws_cleanup_verification.json) |
| **AWS Free Plan & Financial Impact** | Account remains **`FREE` / `ACTIVE`** (`expires 2027-01-24`); credits `$99.999975 -> $179.999975` (`+$80` AWS onboarding credits; est. `~$0.05–$0.08` delayed settlement); **`₹0.00` spent** | [`CLOUD_COST_REPORT.md`](../CLOUD_COST_REPORT.md) |
