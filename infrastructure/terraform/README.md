# PredictIQ Terraform AWS Infrastructure

> [!WARNING]
> Provisioning AWS EC2, RDS, and S3 resources incurs real AWS charges unless within AWS Free Tier limits. Do NOT run `terraform apply` unless you intend to deploy live AWS infrastructure.

## Resources Defined
- **VPC (`vpc.tf`)**: Isolated VPC (`10.42.0.0/16`), public subnet for EC2, two private subnets across AZs for RDS.
- **Security Groups (`security_groups.tf`)**: Restricted ingress on 80/443/22 to `allowed_admin_cidr`; RDS port 5432 restricted strictly to EC2 Security Group.
- **EC2 (`ec2.tf`)**: Ubuntu 22.04 host with IMDSv2 enforced, encrypted gp3 volume, Docker installation bootstrap.
- **S3 (`s3.tf`)**: Versioning + AES256 server-side encryption + public access blocked.
- **IAM (`iam.tf`)**: Least-privilege instance role granting access solely to the provisioned S3 bucket and CloudWatch log group.
- **Optional RDS (`rds.tf`)**: PostgreSQL 16.4 (`create_rds = true`), encrypted storage, private subnet only.

## Estimated Monthly Cost (us-east-1, On-Demand Reference)
- `t3.medium` EC2 (~$30/mo) + 30GB gp3 (~$2.40/mo)
- Optional `db.t3.micro` RDS (~$13/mo)
- S3 & CloudWatch Logs: usage-based (~$1–$5/mo for low-traffic workloads)

## Commands
```bash
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform fmt -check
terraform validate
terraform plan
# Only run when ready to deploy billable cloud resources:
# terraform apply
# Cleanup to avoid ongoing charges:
# terraform destroy
```
