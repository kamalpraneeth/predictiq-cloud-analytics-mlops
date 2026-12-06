resource "aws_cloudwatch_log_group" "app_logs" {
  name              = "/aws/predictiq/${var.environment}/application"
  retention_in_days = 14
}

resource "aws_cloudwatch_metric_alarm" "ec2_high_cpu" {
  alarm_name          = "${var.project_name}-${var.environment}-ec2-high-cpu"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  alarm_description   = "PredictIQ EC2 CPU utilization exceeded 80% for 10 minutes"

  dimensions = {
    InstanceId = aws_instance.predictiq_app.id
  }
}

resource "aws_cloudwatch_metric_alarm" "ec2_status_check" {
  alarm_name          = "${var.project_name}-${var.environment}-ec2-status-failed"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "StatusCheckFailed"
  namespace           = "AWS/EC2"
  period              = 60
  statistic           = "Maximum"
  threshold           = 0
  alarm_description   = "PredictIQ EC2 instance failed AWS status checks"

  dimensions = {
    InstanceId = aws_instance.predictiq_app.id
  }
}
