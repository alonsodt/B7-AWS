# =============================================================
# outputs.tf — Valores que Terraform nos "devuelve" al terminar
# =============================================================
# Los workflows los leen con `terraform output -raw <nombre>` para configurar los scripts
# (bucket, base de datos...) sin escribir esos valores en ningún fichero del repositorio.

output "bucket" {
  description = "Bucket S3 de los PDF, manifiestos y extracciones"
  value       = aws_s3_bucket.datos.bucket
}

output "db_cluster_arn" {
  description = "ARN del clúster de Aurora (para la Data API)"
  value       = aws_rds_cluster.kid.arn
}

output "db_secret_arn" {
  description = "ARN del secreto con las credenciales de la base de datos (no es la contraseña)"
  value       = local.secreto_bd_arn
}

output "db_name" {
  value = aws_rds_cluster.kid.database_name
}

output "ecr_repository_url" {
  description = "Dirección del repositorio de imágenes de la app"
  value       = aws_ecr_repository.app.repository_url
}

output "api_url" {
  description = "URL pública de la API (añade /docs para la documentación interactiva)"
  value       = aws_lambda_function_url.api.function_url
}

output "app_url" {
  description = "URL pública de la aplicación Streamlit"
  # ECS Express devuelve el dominio en ingress_paths[*].endpoint; le añadimos https:// si no lo trae
  value = try(
    startswith(aws_ecs_express_gateway_service.app.ingress_paths[0].endpoint, "http")
    ? aws_ecs_express_gateway_service.app.ingress_paths[0].endpoint
    : "https://${aws_ecs_express_gateway_service.app.ingress_paths[0].endpoint}",
    null
  )
}
