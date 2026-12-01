data "aws_caller_identity" "current" {}

resource "aws_iam_role" "glue_ingestion_role" {
  name = "${var.project_name}-${var.environment}-glue-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "glue.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
}

# Permisos base del servicio Glue (logs en CloudWatch y métricas)
resource "aws_iam_role_policy_attachment" "glue_service" {
  role       = aws_iam_role.glue_ingestion_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

# Acceso restringido únicamente a nuestro Data Lake S3 y Glue Catalog
resource "aws_iam_role_policy" "glue_s3_least_privilege" {
  name = "s3-datalake-access"
  role = aws_iam_role.glue_ingestion_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:ListBucket"
        ]
        Resource = [
          aws_s3_bucket.datalake.arn,
          "${aws_s3_bucket.datalake.arn}/*"
        ]
      }
    ]
  })
}