# PredictIQ Terraform AWS Infrastructure (Phase 18 Verified Live)

> [!WARNING]
> Provisioning live AWS resources consumes AWS Free Plan credits or incurs standard On-Demand charges once credits expire. Always review `terraform plan` against [CLOUD_COST_REPORT.md](../../CLOUD_COST_REPORT.md) and destroy ephemeral verification stacks promptly before the `ExpirationDate` tag deadline (`2027-01-15`).

## Resources Defined (39 Terraform Resources across 10 AWS Services)
- **VPC (`vpc.tf`)**: Isolated VPC (`10.42.0.0/16`), 1 public subnet (`map_public_ip_on_launch = false`), 2 private AZ subnets for RDS, Internet Gateway — **zero NAT Gateways** (avoids `$32.85/mo`).
- **Security Groups (`security_groups.tf`)**: Restricted ingress (`80`/`443`) to `allowed_admin_cidr` (`/32`), SSH disabled by default (`enable_ssh = false`), VPC-internal DNS & PostgreSQL egress, RDS `5432` strictly restricted to `app_sg`.
- **Amazon EC2 (`ec2.tf`)**: Dynamic official Canonical Ubuntu 24.04 LTS AMI (`t3.micro` default), **IMDSv2 required** (`http_tokens = "required"`, hop limit `2` for keyless container IAM access), 20 GB encrypted `gp3` root volume (`delete_on_termination = true`), 2 GB swapfile + Docker + `psql` + AWS CLI + SSM Agent bootstrap.
- **Amazon RDS PostgreSQL (`rds.tf`)**: Private Single-AZ PostgreSQL `16.11` (`db.t3.micro`, 20 GB encrypted `gp3`, `publicly_accessible = false`, `pgvector` supported, opt-in `create_rds`).
- **Amazon S3 (`s3.tf`)**: Private artifacts/datasets/MLflow bucket with versioning, SSE-AES256 (`$0.00`), all 4 PublicAccessBlock flags enabled, **TLS-only (`aws:SecureTransport = false` Deny)** bucket policy, and 30-day `exports/` lifecycle expiration.
- **Amazon ECR (`ecr.tf`)**: Private immutable container repository (`image_tag_mutability = "IMMUTABLE"`, `scan_on_push = true`, AES256, max-2 tagged image lifecycle policy to remain under the 500 MB Free Tier).
- **AWS Lambda (`lambda.tf`, `lambda/dataset_audit_processor.py`)**: Serverless Python 3.12 dataset SHA-256 integrity & quality audit processor (256 MB, X-Ray Active tracing, least-privilege S3/CloudWatch IAM role, 14-day CloudWatch Log Group).
- **AWS IAM (`iam.tf`)**: Least-privilege `ec2_role` (scoped S3, ECR, CloudWatch, SSM) and `lambda_audit_role` (scoped S3 `datasets/*` read, `audit-reports/*` write, `PredictIQ/Serverless` metrics).
- **AWS Systems Manager (`ssm.tf`)**: 5 Standard Parameter Store keys (`/predictiq/<env>/*`, Always Free) + `AmazonSSMManagedInstanceCore` for zero-SSH Session Manager & Run Command administration.
- **Amazon CloudWatch (`cloudwatch.tf`)**: Application & Lambda log groups (14-day retention) + 3 Metric Alarms (EC2 high CPU, EC2 status check failed, Lambda audit errors — within Always Free 10-alarm tier).
- **AWS Budgets (`budgets.tf`)**: Monthly USD cost guardrail (`80%` actual / `100%` forecasted email alerts; within Always Free 2-budget tier).
- **Governance Tags (`providers.tf`)**: `default_tags` automatically stamps `Project`, `Environment`, `ManagedBy`, `Owner`, `Purpose`, and `ExpirationDate` on every provisioned resource.

## Commands
See [docs/AWS_DEPLOYMENT.md](../../docs/AWS_DEPLOYMENT.md) for the complete zero-root-key `aws login` + least-privilege deployer role + `terraform apply` + live verification + `terraform destroy` cleanup runbook.

```bash
terraform fmt -check -recursive
terraform init
terraform validate
terraform plan -var-file="path/outside/repo/phase18.tfvars" -out="path/outside/repo/phase18.tfplan"
terraform apply "path/outside/repo/phase18.tfplan"
# Mandatory cleanup:
terraform destroy -var-file="path/outside/repo/phase18.tfvars"
```
