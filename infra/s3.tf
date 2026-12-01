resource "random_id" "bucket_suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "datalake" {
  bucket        = "${var.project_name}-${var.environment}-${random_id.bucket_suffix.hex}"
  force_destroy = true # Permite terraform destroy limpio en entorno dev
}

# Seguridad CBUAE/NESA: bloqueo estricto de acceso público
resource "aws_s3_bucket_public_access_block" "datalake" {
  bucket                  = aws_s3_bucket.datalake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Cifrado en reposo (SSE-S3, $0 coste adicional)
resource "aws_s3_bucket_server_side_encryption_configuration" "datalake" {
  bucket = aws_s3_bucket.datalake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Reglas FinOps: evitar acumulación de basura en resultados de Athena y landing
resource "aws_s3_bucket_lifecycle_configuration" "datalake" {
  bucket = aws_s3_bucket.datalake.id

  rule {
    id     = "expire-athena-results"
    status = "Enabled"

    filter {
      prefix = "athena-results/"
    }

    expiration {
      days = 7
    }
  }

  rule {
    id     = "expire-landing-files"
    status = "Enabled"

    filter {
      prefix = "landing/"
    }

    expiration {
      days = 30
    }
  }

  rule {
    id     = "abort-incomplete-multipart"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# Prefijos lógicos iniciales para visibilidad en consola
resource "aws_s3_object" "prefixes" {
  for_each = toset([
    "landing/",
    "raw/",
    "silver/",
    "gold/",
    "audit/",
    "scripts/",
    "athena-results/"
  ])
  bucket  = aws_s3_bucket.datalake.id
  key     = each.value
  content = ""
}