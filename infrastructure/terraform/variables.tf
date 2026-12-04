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
  description = "Restrict SSH/HTTP admin access to your public IP (/32)"
  default     = "0.0.0.0/0"
}

variable "ec2_instance_type" {
  type        = string
  description = "EC2 instance size"
  default     = "t3.medium"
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
