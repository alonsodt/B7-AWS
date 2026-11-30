# =============================================================
# api.tf — La API: FastAPI en AWS Lambda con una Function URL pública
# =============================================================

locals {
  secreto_bd_arn = aws_rds_cluster.kid.master_user_secret[0].secret_arn
}

# --- Rol IAM: "la identidad" con la que se ejecuta la Lambda ---
# assume_role_policy dice QUIÉN puede usar el rol (el servicio Lambda);
# las políticas de abajo dicen QUÉ puede hacer con él.
resource "aws_iam_role" "api" {
  name = "${var.prefijo}-api"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Permiso para escribir logs en CloudWatch (para ver errores)
resource "aws_iam_role_policy_attachment" "api_logs" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Principio de "mínimo privilegio": la API SOLO puede lanzar SQL en NUESTRO clúster
# y leer SOLO el secreto de su contraseña. Nada de S3, ni de Bedrock, ni de otras bases de datos.
resource "aws_iam_role_policy" "api_bd" {
  name = "acceso-base-datos"
  role = aws_iam_role.api.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["rds-data:ExecuteStatement"]
        Resource = aws_rds_cluster.kid.arn
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = local.secreto_bd_arn
      }
    ]
  })
}

# Los logs se borran a los 7 días (no necesitamos más y así no acumulamos coste)
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${var.prefijo}-api"
  retention_in_days = 7
}

# --- La función Lambda ---
resource "aws_lambda_function" "api" {
  function_name = "${var.prefijo}-api"
  role          = aws_iam_role.api.arn
  runtime       = "python3.12"
  handler       = "api.main.handler" # fichero api/main.py, variable `handler` (Mangum)
  filename      = var.api_zip
  # Si cambia el contenido del zip, cambia este hash y Terraform sube la nueva versión
  source_code_hash = filebase64sha256(var.api_zip)
  timeout          = 60 # segundos; de sobra aunque la base de datos tenga que despertarse
  memory_size      = 512

  environment {
    variables = {
      DB_CLUSTER_ARN = aws_rds_cluster.kid.arn
      DB_SECRET_ARN  = local.secreto_bd_arn
      DB_NAME        = aws_rds_cluster.kid.database_name
    }
  }

  depends_on = [aws_cloudwatch_log_group.api, aws_iam_role_policy_attachment.api_logs]
}

# --- La URL pública de la función ---
# authorization_type = "NONE": cualquiera puede llamarla (es la API pública de la práctica).
# Es seguro porque la API solo LEE y solo devuelve los datos que queremos enseñar.
resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"
}

# Desde octubre de 2025, AWS exige DOS permisos para que una Function URL pública funcione:
# 1) poder llamar a la URL...
resource "aws_lambda_permission" "url_publica" {
  statement_id           = "PermitirFunctionUrlPublica"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.api.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

# 2) ...y poder invocar la función, pero SOLO a través de la URL (no por otras vías).
resource "aws_lambda_permission" "invocar_via_url" {
  statement_id             = "PermitirInvocarSoloViaUrl"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.api.function_name
  principal                = "*"
  invoked_via_function_url = true
}
