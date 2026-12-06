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
  description = "Deployment environment (dev, staging, prod)"
  default     = "dev"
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
  description = "Explicit outbound CIDRs allowed from the application security group (defaults to VPC CIDR; override with VPC endpoints or specific CIDRs for production)"
  default     = ["10.42.0.0/16"]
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

variable "enable_budget_alert" {
  type        = bool
  description = "Provision AWS Budgets cost-control guardrail"
  default     = true
}

variable "monthly_budget_limit_usd" {
  type        = string
  description = "Monthly USD spend alert threshold"
  default     = "1.0"
}

variable "budget_alert_email" {
  type        = string
  description = "Email recipient for AWS Budget alerts"
  default     = "ops@predictiq.example"
}

variable "ec2_instance_type" {
  type        = string
  description = "EC2 instance size (t3.micro for free-tier credit validation; t3.medium for full Compose)"
  default     = "t3.micro"
}

variable "ec2_ami_id" {
  type        = string
  description = "Ubuntu 22.04 LTS AMI ID for target region"
  default     = "ami-0e86e20dae9224db8"
}

variable "create_rds" {
  type        = bool
  description = "Set true to provision optional Amazon RDS PostgreSQL"
  default     = false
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
