# infra/ — Fase 7: Infraestructura como código (Terraform)

**Qué hace:** describe en ficheros `.tf` todos los recursos de AWS. En vez de crearlos a mano en la consola,
Terraform los crea, modifica o borra para que coincidan con lo escrito. Es reproducible y queda en Git.

## Ficheros

| Fichero | Qué crea |
|---|---|
| `versions.tf` | Versión de Terraform y del proveedor AWS; el estado se guarda en S3 (bucket del bootstrap) |
| `variables.tf` | Parámetros: región, prefijo de nombres, ruta del zip de la API, etiqueta de la imagen |
| `s3.tf` | Bucket privado y cifrado para PDF, manifiestos y extracciones |
| `aurora.tf` | Aurora PostgreSQL Serverless v2 (0-2 ACU, auto-pausa, Data API, sin acceso por red) |
| `api.tf` | Lambda con FastAPI + Function URL pública + permisos mínimos (solo SQL en nuestro clúster) |
| `app.tf` | Repositorio ECR + servicio ECS Express Mode con la app Streamlit |
| `outputs.tf` | Valores que leen los workflows: bucket, ARNs de la BD, URL de la API y de la app |
| `bootstrap/bootstrap.sh` | **Manual, una vez, en CloudShell:** bucket del estado + OIDC + rol para GitHub |
| `.terraform.lock.hcl` | «Candado» de versiones del proveedor (todos usamos exactamente la misma) |

## Conceptos clave (nivel básico)

- **Estado (`terraform.tfstate`)**: fichero donde Terraform apunta qué ha creado. Vive en un bucket S3 privado
  (no en el repo: puede contener datos sensibles y lo compartimos entre todos).
- **`plan`**: enseña qué va a cambiar **sin tocar nada**. **`apply`**: lo aplica (puede costar dinero).
  **`destroy`**: lo borra todo.
- **OIDC**: GitHub Actions entra en AWS **sin claves**. AWS confía en los tokens que firma GitHub y presta el rol
  solo a workflows de `alonsodt/B7-AWS` en `main`.
- **`-target`**: aplicar solo un recurso. El despliegue lo usa una vez para crear ECR antes que la app
  (la app no puede arrancar sin imagen y la imagen no se puede subir sin ECR).

## Cómo se despliega

No hace falta instalar nada: lo hace GitHub Actions. Pasos en [docs/pasos-manuales.md](../docs/pasos-manuales.md).

| Workflow | Cuándo | Qué hace |
|---|---|---|
| `ci.yml` | cada push y PR | `pytest` + `terraform fmt -check` + `terraform validate` (sin AWS) |
| `secretos.yml` | cada push y PR | gitleaks busca claves en todo el historial |
| `desplegar.yml` | push a `main` que toque infra/api/app/base_datos, o a mano | zip API → ECR → imagen Docker → `plan` + `apply` → crea tablas → comprueba `/health` |
| `pipeline.yml` | a mano | captura → extracción Bedrock → carga → evaluación |
| `destruir.yml` | a mano, escribiendo DESTRUIR | `terraform destroy` |

Para probar Terraform en local (opcional): `terraform init -backend=false && terraform validate`.

## Costes aproximados (región eu-west-1)

| Recurso | Coste | Comentario |
|---|---|---|
| App en ECS Express (1 tarea 0,25 vCPU / 1 GB + balanceador) | ~0,8-1 $/día | **lo más caro**: corre 24 h. Destruir al acabar |
| Aurora Serverless v2 | céntimos/día si está pausada; ~0,15 $/h mientras se usa | se pausa sola a los 30 min |
| Lambda + Function URL | ~0 (capa gratuita) | |
| S3, ECR, CloudWatch | céntimos | |
| Bedrock (49 KID con Kimi K3.1) | < 1 $ por ejecución completa | solo se paga lo que se extrae; no se repite |

Total estimado para una semana de práctica: **~10 $**. Con la alerta de presupuesto (paso A2) estáis cubiertos.

## Si algo falla

| Error | Causa probable | Qué hacer |
|---|---|---|
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` | Variables mal copiadas, el workflow no se lanzó desde `main`, o el rol solo acepta el formato antiguo de identidad de GitHub (los repos nuevos usan IDs: `repo:usuario@ID/repo@ID:...`) | Revisar `AWS_ROLE_ARN`, lanzar desde `main` y volver a ejecutar `bootstrap.sh` (acepta los dos formatos) |
| `AccessDeniedException` en Bedrock | Modelo no habilitado / formulario de Anthropic pendiente | Paso A3 de pasos manuales |
| `ValidationException ... model identifier is invalid` | El id del modelo no existe en la región | Lanzar `pipeline` con otro `modelo` (copiar el id del catálogo de Bedrock) |
| `InvalidParameterCombination` en Aurora | Versión de PostgreSQL no disponible | Añadir otra versión 16.x a `preferred_versions` en `aurora.tf` |
| La app no arranca (servicio en bucle) | Error en `app.py` o en la imagen | CloudWatch → Log groups → `/ecs/kid-b7-app` |
| La API da 403 | Falta uno de los dos permisos de la Function URL | Revisar `aws_lambda_permission` en `api.tf` |
| La API da 500 | Error en el código o en la BD | CloudWatch → `/aws/lambda/kid-b7-api` |

## Limpieza al acabar

1. *Actions → **destruir** → Run workflow*, escribiendo `DESTRUIR`. Borra todo lo de Terraform (incluidos los datos).
2. Lo del bootstrap (no cuesta casi nada, pero por limpieza), en CloudShell:
   ```bash
   aws iam detach-role-policy --role-name github-actions-kid-b7 --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
   aws iam delete-role --role-name github-actions-kid-b7
   CUENTA=$(aws sts get-caller-identity --query Account --output text)
   aws iam delete-open-id-connect-provider --open-id-connect-provider-arn arn:aws:iam::${CUENTA}:oidc-provider/token.actions.githubusercontent.com
   aws s3 rb s3://kid-b7-tfstate-${CUENTA} --force   # si da error por las versiones, vaciadlo desde la consola
   ```
3. Borrar la alerta de presupuesto si ya no la queréis.
