# =============================================================
# versions.tf — Versión de Terraform, del proveedor de AWS y dónde se guarda el "estado"
# =============================================================

terraform {
  # 1.10 o superior: necesario para el bloqueo del estado directamente en S3 (use_lockfile)
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source = "hashicorp/aws"
      # ~> 6.70 = cualquier 6.x a partir de la 6.70. Necesitamos una versión reciente porque
      # ECS Express Mode (aws_ecs_express_gateway_service) es un servicio nuevo.
      version = "~> 6.70"
    }
  }

  # El ESTADO de Terraform (qué recursos ha creado) se guarda en un bucket S3 privado,
  # no en el repositorio: puede contener datos sensibles y lo compartimos entre todos.
  # El nombre del bucket y la región NO están aquí: se pasan al ejecutar
  #   terraform init -backend-config="bucket=..." -backend-config="region=..."
  # (en GitHub Actions salen de las variables del repositorio). Así no escribimos nada de
  # nuestra cuenta en un repo público.
  backend "s3" {
    key          = "practica-b7/terraform.tfstate"
    encrypt      = true
    use_lockfile = true # evita que dos despliegues a la vez estropeen el estado
  }
}

provider "aws" {
  region = var.region

  # Etiquetas que se ponen solas en TODOS los recursos: así, en la consola de AWS y en la
  # factura, se ve qué pertenece a este proyecto.
  default_tags {
    tags = {
      Proyecto      = "practica-b7-kid"
      GestionadoPor = "terraform"
    }
  }
}
