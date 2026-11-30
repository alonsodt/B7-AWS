# =============================================================
# app.tf — La aplicación Streamlit en Amazon ECS Express Mode
# =============================================================
#
# ECS (Elastic Container Service) ejecuta contenedores Docker. "Express Mode" es la forma
# simplificada: le das una imagen y te devuelve una URL HTTPS pública; él crea por debajo
# el balanceador de carga, el certificado, el escalado, etc.
#
# Flujo: GitHub Actions construye la imagen (app/Dockerfile) -> la sube a ECR (el "almacén
# de imágenes" de AWS) -> ECS Express la descarga y la ejecuta.

# --- Almacén de imágenes Docker ---
resource "aws_ecr_repository" "app" {
  name         = "${var.prefijo}-app"
  force_delete = true # permite borrarlo con terraform destroy aunque tenga imágenes

  image_scanning_configuration {
    scan_on_push = true # AWS analiza la imagen buscando vulnerabilidades conocidas
  }
}

# Guardamos solo las 5 últimas imágenes (cada despliegue sube una nueva)
resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Conservar solo las 5 imagenes mas recientes"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 5 }
      action       = { type = "expire" }
    }]
  })
}

# --- Rol de "ejecución": permite a ECS descargar la imagen de ECR y escribir logs ---
resource "aws_iam_role" "app_ejecucion" {
  name = "${var.prefijo}-app-ejecucion"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "app_ejecucion" {
  role       = aws_iam_role.app_ejecucion.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# --- Rol de "infraestructura": permite a ECS Express crear el balanceador, certificados... ---
resource "aws_iam_role" "app_infraestructura" {
  name = "${var.prefijo}-app-infraestructura"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ecs.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy_attachment" "app_infraestructura" {
  role       = aws_iam_role.app_infraestructura.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.prefijo}-app"
  retention_in_days = 7
}

resource "aws_ecs_cluster" "kid" {
  name = var.prefijo
}

# --- El servicio ---
# Fíjate en que la app NO recibe ningún permiso sobre la base de datos ni S3: solo conoce
# la URL de la API. La API es la única que toca los datos.
resource "aws_ecs_express_gateway_service" "app" {
  service_name            = "${var.prefijo}-app"
  cluster                 = aws_ecs_cluster.kid.name
  execution_role_arn      = aws_iam_role.app_ejecucion.arn
  infrastructure_role_arn = aws_iam_role.app_infraestructura.arn

  cpu               = "256"             # 0,25 vCPU: suficiente para un dashboard con pocos usuarios
  memory            = "1024"            # 1 GB
  health_check_path = "/_stcore/health" # Streamlit responde "ok" aquí si está vivo

  primary_container {
    image          = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
    container_port = 8501

    aws_logs_configuration {
      log_group         = aws_cloudwatch_log_group.app.name
      log_stream_prefix = "app"
    }

    environment {
      name  = "API_URL"
      value = aws_lambda_function_url.api.function_url
    }
  }

  # Exactamente 1 contenedor: no necesitamos más y así el coste es fijo y pequeño
  scaling_target {
    min_task_count            = 1
    max_task_count            = 1
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 60
  }

  wait_for_steady_state = true # Terraform espera a que la app esté funcionando de verdad

  # Recomendación de la documentación: así, al destruir, los permisos se borran DESPUÉS del servicio
  depends_on = [
    aws_iam_role_policy_attachment.app_ejecucion,
    aws_iam_role_policy_attachment.app_infraestructura,
  ]
}
