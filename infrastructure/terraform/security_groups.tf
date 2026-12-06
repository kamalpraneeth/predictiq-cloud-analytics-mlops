resource "aws_security_group" "app_sg" {
  name        = "${var.project_name}-${var.environment}-app-sg"
  description = "Restricted ingress for PredictIQ EC2 host (SSM Session Manager preferred over SSH)"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTPS from authorized verification CIDR only"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [var.allowed_admin_cidr]
  }

  ingress {
    description = "HTTP (Reverse Proxy / Application verification from authorized CIDR only)"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = [var.allowed_admin_cidr]
  }

  dynamic "ingress" {
    for_each = var.enable_ssh ? [1] : []
    content {
      description = "Optional SSH Admin (disabled by default in favor of SSM)"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = [var.allowed_admin_cidr]
    }
  }

  egress {
    description = "Outbound HTTPS for AWS APIs (SSM, S3, ECR, CloudWatch) and container registry pulls"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = var.allowed_egress_cidrs
  }

  dynamic "egress" {
    for_each = var.enable_http_package_egress ? [1] : []
    content {
      description = "Optional outbound HTTP for Ubuntu EC2 apt package mirrors during bootstrap"
      from_port   = 80
      to_port     = 80
      protocol    = "tcp"
      cidr_blocks = var.allowed_egress_cidrs
    }
  }

  egress {
    description = "VPC internal DNS resolution (UDP 53)"
    from_port   = 53
    to_port     = 53
    protocol    = "udp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }

  egress {
    description = "VPC internal DNS resolution (TCP 53)"
    from_port   = 53
    to_port     = 53
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }

  egress {
    description = "Outbound PostgreSQL traffic strictly within VPC CIDR"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }
}

resource "aws_security_group" "rds_sg" {
  name        = "${var.project_name}-${var.environment}-rds-sg"
  description = "Restrict PostgreSQL 5432 strictly to EC2 application security group"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "PostgreSQL from App SG only"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.app_sg.id]
  }

  egress {
    description = "Restrict RDS outbound traffic strictly to VPC CIDR"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }
}
