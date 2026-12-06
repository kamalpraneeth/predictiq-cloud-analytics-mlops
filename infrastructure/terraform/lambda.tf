data "archive_file" "dataset_audit_zip" {
  type        = "zip"
  source_file = "${path.module}/lambda/dataset_audit_processor.py"
  output_path = "${path.module}/lambda/dataset_audit_processor.zip"
}

resource "aws_cloudwatch_log_group" "lambda_audit_logs" {
  name              = "/aws/lambda/${var.project_name}-${var.environment}-dataset-audit"
  retention_in_days = 14
}

resource "aws_iam_role" "lambda_audit_role" {
  name = "${var.project_name}-${var.environment}-lambda-audit-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "lambda_audit_least_privilege" {
  name = "${var.project_name}-${var.environment}-lambda-audit-policy"
  role = aws_iam_role.lambda_audit_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowScopedCloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "${aws_cloudwatch_log_group.lambda_audit_logs.arn}:*"
      },
      {
        Sid    = "AllowScopedS3DatasetReadAndReceiptWrite"
        Effect = "Allow"
        Action = [
          "s3:GetObject"
        ]
        Resource = "${aws_s3_bucket.artifacts.arn}/datasets/*"
      },
      {
        Sid    = "AllowScopedS3AuditReceiptWrite"
        Effect = "Allow"
        Action = [
          "s3:PutObject"
        ]
        Resource = "${aws_s3_bucket.artifacts.arn}/audit-reports/*"
      },
      {
        Sid      = "AllowScopedCloudWatchMetric"
        Effect   = "Allow"
        Action   = "cloudwatch:PutMetricData"
        Resource = "*"
        Condition = {
          StringEquals = {
            "cloudwatch:namespace" = "PredictIQ/Serverless"
          }
        }
      }
    ]
  })
}

resource "aws_lambda_function" "dataset_audit" {
  function_name    = "${var.project_name}-${var.environment}-dataset-audit"
  description      = "PredictIQ serverless S3 dataset SHA-256 integrity and data-quality audit processor"
  role             = aws_iam_role.lambda_audit_role.arn
  handler          = "dataset_audit_processor.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.dataset_audit_zip.output_path
  source_code_hash = data.archive_file.dataset_audit_zip.output_base64sha256
  memory_size      = 256
  timeout          = 30

  tracing_config {
    mode = "Active"
  }

  environment {
    variables = {
      ARTIFACTS_BUCKET = aws_s3_bucket.artifacts.bucket
      ENVIRONMENT      = var.environment
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda_audit_logs,
    aws_iam_role_policy.lambda_audit_least_privilege
  ]
}
