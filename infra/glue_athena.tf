# Bases de datos del Glue Data Catalog (Metadata gratuita hasta 1M de objetos)
locals {
  glue_databases = {
    bronze = "uae_bank_bronze"
    silver = "uae_bank_silver"
    gold   = "uae_bank_gold"
    audit  = "uae_bank_audit" # Cuarentena de store_failures de dbt
  }
}

resource "aws_glue_catalog_database" "medallion" {
  for_each    = local.glue_databases
  name        = each.value
  description = "Capa ${each.key} - UAE Digital & Islamic Banking Data Platform"
}

# Athena Workgroup con Engine v3 (obligatorio para Apache Iceberg) y tope de 1 GB/query
resource "aws_athena_workgroup" "banking" {
  name          = "${var.project_name}-${var.environment}-wg"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 1073741824 # 1 GB max por query (FinOps Guardrail)

    engine_version {
      selected_engine_version = "Athena engine version 3"
    }

    result_configuration {
      output_location = "s3://${aws_s3_bucket.datalake.bucket}/athena-results/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}