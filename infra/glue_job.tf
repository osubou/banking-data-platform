resource "aws_s3_object" "glue_script_landing_to_bronze" {
  bucket = aws_s3_bucket.datalake.bucket
  key    = "scripts/glue_landing_to_bronze.py"
  source = "${path.module}/../ingestion/glue_landing_to_bronze.py"
  etag   = filemd5("${path.module}/../ingestion/glue_landing_to_bronze.py")
}

resource "aws_glue_job" "landing_to_bronze" {
  name         = "${var.project_name}-${var.environment}-landing-to-bronze"
  role_arn     = aws_iam_role.glue_ingestion_role.arn
  max_capacity = 0.0625 # FinOps: 1/16 DPU (~$0.03/hora)
  timeout      = 10     # Guardrail anti-bucle: corta a los 10 min

  command {
    name            = "pythonshell"
    script_location = "s3://${aws_s3_bucket.datalake.bucket}/${aws_s3_object.glue_script_landing_to_bronze.key}"
    python_version  = "3.9"
  }

  default_arguments = {
    "--job-language" = "python"
    "--library-set"  = "analytics"
    "--BUCKET_NAME"  = aws_s3_bucket.datalake.bucket
    "--BRONZE_DB"    = aws_glue_catalog_database.medallion["bronze"].name
  }
}

output "glue_job_name" {
  value = aws_glue_job.landing_to_bronze.name
}