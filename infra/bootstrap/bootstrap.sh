#!/usr/bin/env bash
# =============================================================================
# bootstrap.sh — Arranque inicial (se ejecuta UNA vez, a mano, en AWS CloudShell)
# =============================================================================
#
# ¿Por qué este paso es manual? Es el problema del "huevo y la gallina":
# GitHub Actions necesita PERMISO para entrar en AWS y crear la infraestructura, y ese
# permiso (un rol IAM) hay que crearlo antes, desde dentro de AWS. También el bucket donde
# Terraform guarda su estado tiene que existir antes de que Terraform arranque.
#
# Qué crea:
#   1. Un bucket S3 privado para el estado de Terraform (con versiones, por si acaso).
#   2. El "proveedor OIDC" de GitHub en IAM: le dice a AWS que confíe en los tokens que
#      firma GitHub Actions.
#   3. Un rol IAM que SOLO puede asumir un workflow de NUESTRO repositorio en la rama main.
#
# Cómo usarlo:
#   1. Entra en la consola de AWS, región eu-west-1 (Irlanda), y abre CloudShell
#      (icono ">_" arriba a la derecha). CloudShell ya tiene tus permisos: no hace falta ninguna clave.
#   2. Sube este fichero (Actions -> Upload file) o pégalo, y ejecuta:
#          bash bootstrap.sh alonsodt/B7-AWS
#      (si falla la consulta a GitHub: bash bootstrap.sh alonsodt/B7-AWS 215291739 1467758857)
#   3. Copia los 3 valores que imprime al final en GitHub:
#      Settings -> Secrets and variables -> Actions -> pestaña "Variables" -> New repository variable
#
# Es seguro ejecutarlo dos veces: si algo ya existe, lo dice y sigue.
# =============================================================================

set -euo pipefail   # parar ante cualquier error (y no usar variables sin definir)

REPO="${1:?Uso: bash bootstrap.sh <usuario>/<repositorio>   (p. ej. alonsodt/B7-AWS)}"
REGION="${AWS_REGION:-eu-west-1}"
ROL="github-actions-kid-b7"

CUENTA=$(aws sts get-caller-identity --query Account --output text)
BUCKET_ESTADO="kid-b7-tfstate-${CUENTA}"
echo "Cuenta: ${CUENTA} | Región: ${REGION} | Repositorio: ${REPO}"

# --- 1) Bucket del estado de Terraform ---------------------------------------
if aws s3api head-bucket --bucket "${BUCKET_ESTADO}" 2>/dev/null; then
  echo "[1/3] El bucket ${BUCKET_ESTADO} ya existía"
else
  aws s3api create-bucket --bucket "${BUCKET_ESTADO}" --region "${REGION}" \
    --create-bucket-configuration LocationConstraint="${REGION}" >/dev/null
  echo "[1/3] Bucket ${BUCKET_ESTADO} creado"
fi
# Versionado: si el estado se estropea, podemos recuperar una versión anterior
aws s3api put-bucket-versioning --bucket "${BUCKET_ESTADO}" --versioning-configuration Status=Enabled
# Bloquear cualquier acceso público (el estado puede contener datos sensibles)
aws s3api put-public-access-block --bucket "${BUCKET_ESTADO}" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# --- 2) Proveedor OIDC de GitHub ----------------------------------------------
OIDC_ARN="arn:aws:iam::${CUENTA}:oidc-provider/token.actions.githubusercontent.com"
if aws iam get-open-id-connect-provider --open-id-connect-provider-arn "${OIDC_ARN}" >/dev/null 2>&1; then
  echo "[2/3] El proveedor OIDC de GitHub ya existía"
else
  aws iam create-open-id-connect-provider \
    --url https://token.actions.githubusercontent.com \
    --client-id-list sts.amazonaws.com >/dev/null
  echo "[2/3] Proveedor OIDC de GitHub creado"
fi

# --- 3) Rol para GitHub Actions -------------------------------------------------
# La "política de confianza" dice QUIÉN puede usar el rol. Dos condiciones:
#   aud = sts.amazonaws.com                         -> el token es para AWS
#   sub = repo:<nuestro repo>:ref:refs/heads/main   -> SOLO workflows de nuestro repo en main
# Como el repo es público, esta segunda condición es la que impide que otros repositorios
# (o un pull request de un desconocido) usen nuestra cuenta.
#
# ⚠️ Desde julio de 2026 GitHub identifica los repos NUEVOS con sus IDs numéricos
# ("subject inmutable"): repo:usuario@ID_USUARIO/repo@ID_REPO:ref:refs/heads/main.
# Así, si alguien borra el repo y crea otro con el mismo nombre, NO hereda el permiso.
# Pedimos esos IDs a la API pública de GitHub y aceptamos los dos formatos (viejo y nuevo).
# Los IDs se pueden pasar a mano (2º y 3º argumento) por si la API de GitHub no responde:
# CloudShell comparte IP con muchos usuarios y GitHub limita las consultas anónimas.
#   bash bootstrap.sh alonsodt/B7-AWS 215291739 1467758857
# (Los IDs NO son secretos: cualquiera los ve en https://api.github.com/repos/<usuario>/<repo>)
ID_USUARIO="${2:-}"
ID_REPO="${3:-}"
if [ -z "${ID_REPO}" ]; then
  if ! DATOS_REPO=$(curl -fsS "https://api.github.com/repos/${REPO}"); then
    echo "ERROR: no he podido consultar la API de GitHub (seguramente por límite de peticiones)."
    echo "Vuelve a ejecutarlo pasando los IDs: bash bootstrap.sh ${REPO} <id-usuario> <id-repo>"
    exit 1
  fi
  ID_REPO=$(echo "${DATOS_REPO}" | python3 -c "import sys, json; print(json.load(sys.stdin)['id'])")
  ID_USUARIO=$(echo "${DATOS_REPO}" | python3 -c "import sys, json; print(json.load(sys.stdin)['owner']['id'])")
fi
USUARIO="${REPO%%/*}"     # lo que va antes de la barra: alonsodt
NOMBRE_REPO="${REPO#*/}"  # lo que va después: B7-AWS
SUB_CLASICO="repo:${REPO}:ref:refs/heads/main"
SUB_INMUTABLE="repo:${USUARIO}@${ID_USUARIO}/${NOMBRE_REPO}@${ID_REPO}:ref:refs/heads/main"
echo "Identidades de GitHub aceptadas: ${SUB_CLASICO} | ${SUB_INMUTABLE}"

cat > /tmp/confianza.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "Federated": "${OIDC_ARN}" },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": ["${SUB_CLASICO}", "${SUB_INMUTABLE}"]
      }
    }
  }]
}
EOF

if aws iam get-role --role-name "${ROL}" >/dev/null 2>&1; then
  aws iam update-assume-role-policy --role-name "${ROL}" --policy-document file:///tmp/confianza.json
  echo "[3/3] El rol ${ROL} ya existía: política de confianza actualizada"
else
  aws iam create-role --role-name "${ROL}" --assume-role-policy-document file:///tmp/confianza.json \
    --max-session-duration 3600 >/dev/null
  echo "[3/3] Rol ${ROL} creado"
fi
# Permisos del rol: administrador DENTRO de la cuenta. Terraform tiene que crear roles IAM,
# bases de datos, contenedores... y acotarlo bien llevaría mucho tiempo. Lo compensamos
# limitando MUY bien quién puede usar el rol (la política de confianza de arriba).
# Ver docs/decisiones.md (D-009).
aws iam attach-role-policy --role-name "${ROL}" --policy-arn arn:aws:iam::aws:policy/AdministratorAccess

ROL_ARN=$(aws iam get-role --role-name "${ROL}" --query Role.Arn --output text)

echo
echo "==================================================================="
echo " LISTO. Crea estas 3 variables en GitHub (repo -> Settings ->"
echo " Secrets and variables -> Actions -> Variables -> New repository variable):"
echo
echo "   AWS_ROLE_ARN    = ${ROL_ARN}"
echo "   AWS_REGION      = ${REGION}"
echo "   TF_STATE_BUCKET = ${BUCKET_ESTADO}"
echo
echo " Son VARIABLES, no secretos: no son contraseñas. Lo que protege la"
echo " cuenta es que el rol solo acepta workflows de ${REPO} en main."
echo "==================================================================="
