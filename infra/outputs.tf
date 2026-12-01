output "datalake_bucket_name" {
  value = aws_s3_bucket.datalake.bucket
}

output "athena_workgroup_name" {
  value = aws_athena_workgroup.banking.name
}

output "glue_role_arn" {
  value = aws_iam_role.glue_ingestion_role.arn
}

output "glue_databases" {
  value = [for db in aws_glue_catalog_database.medallion : db.name]
}