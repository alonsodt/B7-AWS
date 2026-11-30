# =============================================================
# aurora.tf — Base de datos PostgreSQL: Aurora Serverless v2 con RDS Data API
# =============================================================
#
# Por qué esta configuración:
#   * Serverless v2: la capacidad (ACU) sube y baja sola según la carga.
#   * min_capacity = 0 + auto-pausa: si nadie la usa durante 30 minutos, se "duerme" y
#     solo pagamos el almacenamiento (céntimos). La primera consulta tras dormirse tarda
#     unos 15-30 s en despertarla (el código reintenta solo, ver base_datos/db.py).
#   * Data API (enable_http_endpoint): consultamos por HTTPS con permisos IAM, sin abrir
#     la base de datos a la red. Por eso su "grupo de seguridad" no permite NINGUNA entrada.
#   * manage_master_user_password: AWS genera la contraseña y la guarda en Secrets Manager.
#     Nunca la vemos ni aparece en el código ni en el estado de Terraform.

# --- Red: usamos la VPC "por defecto" que trae toda cuenta de AWS ---
data "aws_vpc" "defecto" {
  default = true
}

data "aws_subnets" "defecto" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.defecto.id]
  }
}

resource "aws_db_subnet_group" "kid" {
  name       = "${var.prefijo}-bd"
  subnet_ids = data.aws_subnets.defecto.ids
}

# Grupo de seguridad = cortafuegos. Sin reglas de entrada: nadie puede conectarse por red.
# Nosotros entramos por la Data API, que no necesita abrir ningún puerto.
resource "aws_security_group" "bd" {
  name        = "${var.prefijo}-bd"
  description = "Base de datos KID: sin entradas (acceso solo via RDS Data API)"
  vpc_id      = data.aws_vpc.defecto.id
}

# --- Versión de PostgreSQL ---
# Pedimos a AWS la primera versión disponible de esta lista (todas admiten min_capacity = 0
# y Data API). Así no falla si AWS retira una versión concreta.
data "aws_rds_engine_version" "postgres" {
  engine             = "aurora-postgresql"
  preferred_versions = ["16.10", "16.9", "16.8", "16.6", "16.4"]
}

# --- El clúster (la base de datos "lógica") ---
resource "aws_rds_cluster" "kid" {
  cluster_identifier = "${var.prefijo}-bd"
  engine             = "aurora-postgresql"
  engine_mode        = "provisioned" # Serverless v2 se configura así (con instancias db.serverless)
  engine_version     = data.aws_rds_engine_version.postgres.version

  database_name               = "kid"
  master_username             = "kid_admin"
  manage_master_user_password = true # la contraseña la crea y guarda AWS (Secrets Manager)

  enable_http_endpoint   = true # activa la RDS Data API
  db_subnet_group_name   = aws_db_subnet_group.kid.name
  vpc_security_group_ids = [aws_security_group.bd.id]
  storage_encrypted      = true

  serverlessv2_scaling_configuration {
    min_capacity             = 0    # 0 ACU = puede pausarse del todo
    max_capacity             = 2    # techo de capacidad (y de gasto)
    seconds_until_auto_pause = 1800 # se duerme tras 30 minutos sin uso
  }

  # Facilita borrar todo con `terraform destroy` al acabar (en producción serían al revés)
  skip_final_snapshot     = true
  deletion_protection     = false
  backup_retention_period = 1
}

# --- La instancia (la "máquina" que ejecuta la base de datos) ---
resource "aws_rds_cluster_instance" "kid" {
  identifier          = "${var.prefijo}-bd-1"
  cluster_identifier  = aws_rds_cluster.kid.id
  instance_class      = "db.serverless"
  engine              = aws_rds_cluster.kid.engine
  engine_version      = aws_rds_cluster.kid.engine_version
  publicly_accessible = false # regla del enunciado: la base de datos no es pública
}
