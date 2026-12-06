resource "aws_ssm_parameter" "app_env" {
  name        = "/${var.project_name}/${var.environment}/APP_ENV"
  description = "PredictIQ runtime environment"
  type        = "String"
  value       = var.environment == "prod" ? "production" : "staging"
}

resource "aws_ssm_parameter" "storage_backend" {
  name        = "/${var.project_name}/${var.environment}/STORAGE_BACKEND"
  description = "Persistent object storage adapter"
  type        = "String"
  value       = "s3"
}

resource "aws_ssm_parameter" "s3_bucket_name" {
  name        = "/${var.project_name}/${var.environment}/AWS_S3_BUCKET"
  description = "Private PredictIQ artifacts and dataset S3 bucket"
  type        = "String"
  value       = aws_s3_bucket.artifacts.bucket
}

resource "aws_ssm_parameter" "ecr_repository_url" {
  name        = "/${var.project_name}/${var.environment}/ECR_REPOSITORY_URL"
  description = "PredictIQ private Amazon ECR repository URL"
  type        = "String"
  value       = aws_ecr_repository.app.repository_url
}

resource "aws_ssm_parameter" "lambda_audit_function" {
  name        = "/${var.project_name}/${var.environment}/LAMBDA_AUDIT_FUNCTION"
  description = "PredictIQ serverless dataset integrity audit Lambda function name"
  type        = "String"
  value       = aws_lambda_function.dataset_audit.function_name
}

resource "aws_iam_role_policy_attachment" "ssm_managed_core" {
  role       = aws_iam_role.ec2_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "ssm_parameters_read" {
  name = "${var.project_name}-${var.environment}-ssm-read"
  role = aws_iam_role.ec2_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters",
          "ssm:GetParametersByPath"
        ]
        Resource = [
          "arn:aws:ssm:${var.aws_region}:*:parameter/${var.project_name}/${var.environment}",
          "arn:aws:ssm:${var.aws_region}:*:parameter/${var.project_name}/${var.environment}/*"
        ]
      }
    ]
  })
}
