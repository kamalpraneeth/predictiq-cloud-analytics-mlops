variable "aws_region" {
  type        = string
  description = "AWS deployment region"
  default     = "us-east-1"
}

variable "project_name" {
  type        = string
  description = "Resource prefix"
  default     = "predictiq"
}

variable "environment" {
  type        = string
  description = "Deployment environment (dev, verify, staging, prod)"
  default     = "dev"
}

variable "owner" {
  type        = string
  description = "Resource owner tag for lifecycle governance"
  default     = "Batchu Kamal Praneeth"
}

variable "purpose" {
  type        = string
  description = "Resource purpose tag for cost attribution and cleanup governance"
  default     = "Phase18-AWS-Verification"
}

variable "expiration_date" {
  type        = string
  description = "Mandatory cleanup deadline (ISO date before AWS Free plan expiration)"
  default     = "2027-01-15"
}

variable "vpc_cidr" {
  type        = string
  description = "VPC CIDR block"
  default     = "10.42.0.0/16"
}

variable "allowed_admin_cidr" {
  type        = string
  description = "Restrict HTTP/HTTPS/SSH admin access to your public IP (/32)"
  default     = "127.0.0.1/32"
}

variable "allowed_egress_cidrs" {
  type        = list(string)
  description = "Explicit outbound CIDRs allowed for HTTPS from the application security group (defaults to VPC CIDR; override with 0.0.0.0/0 only during ephemeral internet-connected bootstrap without NAT Gateway)"
  default     = ["10.42.0.0/16"]
}

variable "enable_http_package_egress" {
  type        = bool
  description = "Allow outbound HTTP (port 80) to allowed_egress_cidrs for OS apt repository mirrors during EC2 bootstrap"
  default     = false
}

variable "enable_ssh" {
  type        = bool
  description = "Keep false to enforce AWS Systems Manager (SSM) Session Manager without opening port 22"
  default     = false
}

variable "s3_force_destroy" {
  type        = bool
  description = "Allow Terraform destroy to delete non-empty buckets in ephemeral validation environments only"
  default     = false
}

variable "ecr_force_delete" {
  type        = bool
  description = "Allow Terraform destroy to delete non-empty ECR repositories in ephemeral validation environments only"
  default     = false
}

variable "enable_budget_alert" {
  type        = bool
  description = "Provision AWS Budgets cost-control guardrail"
  default     = true
}

variable "monthly_budget_limit_usd" {
  type        = string
  description = "Monthly USD spend alert threshold"
  default     = "10.0"
}

variable "budget_alert_email" {
  type        = string
  description = "Email recipient for AWS Budget alerts"
  default     = "ops@predictiq.example"
}

variable "ec2_instance_type" {
  type        = string
  description = "EC2 instance size (t3.micro for Free Tier / Free plan validation)"
  default     = "t3.micro"
}

variable "ec2_ami_id" {
  type        = string
  description = "Optional pinned Ubuntu LTS AMI ID; leave empty to resolve the latest official Canonical Ubuntu 24.04 LTS AMI dynamically"
  default     = ""
}

variable "ec2_associate_public_ip" {
  type        = bool
  description = "Attach a single ephemeral public IPv4 to EC2 to avoid NAT Gateway ($32.85/mo) in ephemeral verification"
  default     = false
}

variable "create_rds" {
  type        = bool
  description = "Set true to provision Amazon RDS PostgreSQL (Single-AZ db.t3.micro)"
  default     = false
}

variable "rds_engine_version" {
  type        = string
  description = "Orderable Amazon RDS PostgreSQL 16 engine version"
  default     = "16.11"
}

variable "rds_instance_class" {
  type        = string
  description = "Free-tier eligible Single-AZ RDS instance class"
  default     = "db.t3.micro"
}

variable "rds_backup_retention_days" {
  type        = number
  description = "Automated RDS backup retention days (1 for ephemeral verification, 7 for production)"
  default     = 1
}

variable "db_name" {
  type    = string
  default = "predictiq"
}

variable "db_username" {
  type    = string
  default = "predictiq_admin"
}

variable "db_password" {
  type        = string
  sensitive   = true
  description = "RDS master password (inject via TF_VAR_db_password; never commit)"
  default     = ""
}
