variable "aws_region" {
  description = "Región AWS (me-central-1 para residencia de datos UAE, o eu-west-1)"
  type        = string
  default     = "eu-west-1"
}

variable "project_name" {
  description = "Prefijo de recursos del proyecto"
  type        = string
  default     = "uae-bank-dp"
}

variable "environment" {
  description = "Entorno de despliegue"
  type        = string
  default     = "dev"
}