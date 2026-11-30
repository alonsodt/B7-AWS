# =============================================================
# variables.tf — Parámetros de la infraestructura
# =============================================================
# Una variable es un valor que se puede cambiar sin tocar el resto del código.
# Se dan con -var="nombre=valor" al ejecutar terraform (lo hace el workflow de despliegue).

variable "region" {
  description = "Región de AWS donde se crea todo"
  type        = string
  default     = "eu-west-1" # Irlanda: tiene todos los servicios que usamos (Bedrock, ECS Express...)
}

variable "prefijo" {
  description = "Prefijo para los nombres de los recursos, para reconocerlos en la consola"
  type        = string
  default     = "kid-b7"
}

variable "api_zip" {
  description = "Ruta al .zip con el código de la API (lo genera el workflow antes de terraform)"
  type        = string
  default     = "../build/api.zip"
}

variable "image_tag" {
  description = "Etiqueta de la imagen Docker de la app en ECR (el workflow usa el id del commit)"
  type        = string
  default     = "latest"
}
