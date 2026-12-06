terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project        = var.project_name
      Environment    = var.environment
      ManagedBy      = "Terraform"
      Owner          = var.owner
      Purpose        = var.purpose
      ExpirationDate = var.expiration_date
    }
  }
}
