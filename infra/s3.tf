# =============================================================
# s3.tf — Bucket donde guardamos los PDF, los manifiestos y las extracciones
# =============================================================

# "data" = algo que LEEMOS de AWS (no lo creamos). Aquí, el número de nuestra cuenta,
# para que el nombre del bucket sea único en el mundo (los nombres de bucket son globales).
data "aws_caller_identity" "actual" {}

resource "aws_s3_bucket" "datos" {
  bucket = "${var.prefijo}-datos-${data.aws_caller_identity.actual.account_id}"

  # Permite que `terraform destroy` borre el bucket aunque tenga ficheros dentro.
  # En producción no se haría, pero aquí queremos poder limpiarlo todo al acabar la práctica.
  force_destroy = true
}

# Regla del enunciado: los datos NO son públicos. Bloqueamos cualquier acceso público,
# aunque alguien se equivoque más adelante poniendo un permiso abierto.
resource "aws_s3_bucket_public_access_block" "datos" {
  bucket                  = aws_s3_bucket.datos.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Cifrado de los ficheros en disco (AWS lo gestiona; no tenemos que guardar ninguna clave)
resource "aws_s3_bucket_server_side_encryption_configuration" "datos" {
  bucket = aws_s3_bucket.datos.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
