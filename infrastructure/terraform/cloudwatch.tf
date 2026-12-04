resource "aws_cloudwatch_log_group" "app_logs" {
  name              = "/aws/predictiq/${var.environment}/application"
  retention_in_days = 14
}
