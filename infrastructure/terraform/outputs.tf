output "vpc_id" {
  value = aws_vpc.main.id
}

output "ec2_instance_id" {
  value = aws_instance.predictiq_app.id
}

output "ec2_public_ip" {
  value = aws_instance.predictiq_app.public_ip
}

output "s3_artifacts_bucket" {
  value = aws_s3_bucket.artifacts.bucket
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "lambda_function_name" {
  value = aws_lambda_function.dataset_audit.function_name
}

output "rds_endpoint" {
  value = var.create_rds ? aws_db_instance.postgres[0].endpoint : "disabled"
}

output "cloudwatch_log_group" {
  value = aws_cloudwatch_log_group.app_logs.name
}

output "ssm_parameter_prefix" {
  value = "/${var.project_name}/${var.environment}"
}
