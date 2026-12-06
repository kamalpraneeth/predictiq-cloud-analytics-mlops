data "aws_ami" "ubuntu" {
  count       = var.ec2_ami_id == "" ? 1 : 0
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_instance" "predictiq_app" {
  ami                         = var.ec2_ami_id != "" ? var.ec2_ami_id : data.aws_ami.ubuntu[0].id
  instance_type               = var.ec2_instance_type
  subnet_id                   = aws_subnet.public_a.id
  associate_public_ip_address = var.ec2_associate_public_ip
  vpc_security_group_ids      = [aws_security_group.app_sg.id]
  iam_instance_profile        = aws_iam_instance_profile.ec2_profile.name

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # Enforce IMDSv2
    http_put_response_hop_limit = 2          # Allow container IMDSv2 credential access
  }

  root_block_device {
    encrypted             = true
    volume_size           = 20
    volume_type           = "gp3"
    delete_on_termination = true
  }

  user_data = <<-EOF
    #!/bin/bash
    set -euo pipefail
    exec > >(tee /var/log/predictiq-bootstrap.log) 2>&1

    # Configure 2 GB swapfile so 1 GB t3.micro builds containers smoothly without OOM
    if [ ! -f /swapfile ]; then
      fallocate -l 2G /swapfile
      chmod 600 /swapfile
      mkswap /swapfile
      swapon /swapfile
      echo '/swapfile none swap sw 0 0' >> /etc/fstab
    fi

    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y
    apt-get install -y --no-install-recommends docker.io git curl unzip ca-certificates postgresql-client
    curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscliv2.zip
    unzip -q /tmp/awscliv2.zip -d /tmp/awscli-install
    /tmp/awscli-install/aws/install --update
    rm -rf /tmp/awscliv2.zip /tmp/awscli-install
    systemctl enable --now docker
    systemctl enable --now snap.amazon-ssm-agent.amazon-ssm-agent.service || true
    mkdir -p /opt/predictiq
    echo "PREDICTIQ_EC2_BOOTSTRAP_DONE=$(date -u +%Y-%m-%dT%H:%M:%SZ)" > /opt/predictiq/bootstrap.status
  EOF

  tags = {
    Name = "${var.project_name}-${var.environment}-app"
  }
}
