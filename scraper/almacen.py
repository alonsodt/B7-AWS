"""
almacen.py — Guarda los PDF descargados (en local o en Amazon S3) y escribe el manifiesto.

Fase del pipeline: 2 (almacenamiento).

Hay dos "almacenes" con los mismos métodos, para poder probar en local sin AWS y luego
usar S3 sin cambiar el resto del código:

    AlmacenLocal -> carpeta datos/ del ordenador (ignorada por Git)
    AlmacenS3    -> bucket privado de S3

Organización de los ficheros (igual en los dos):

    kid/<fuente>/<sha256>.pdf              el PDF; su nombre es su "huella" SHA-256
    manifiestos/<fecha-hora>.jsonl         una línea por PDF procesado en esa ejecución

¿Por qué el nombre del fichero es su SHA-256?
    La huella depende SOLO del contenido. Si mañana volvemos a descargar el mismo PDF, tendrá
    la misma huella y por tanto el mismo nombre: sabremos que ya lo teníamos y no lo duplicamos.
    Si la gestora publica una versión nueva, la huella cambia y se guarda como documento nuevo.

Metadatos en S3:
    Cada PDF en S3 lleva "etiquetas" (metadatos de usuario) con su origen: fuente, URL, fecha de
    descarga, ISIN y clase según la web. Así el fichero se explica solo aunque perdamos el manifiesto.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote


def calcular_sha256(contenido: bytes) -> str:
    """Huella SHA-256 del contenido (64 caracteres hexadecimales)."""
    return hashlib.sha256(contenido).hexdigest()


def clave_pdf(fuente: str, sha256: str) -> str:
    """Ruta (o "clave", en lenguaje de S3) donde se guarda un PDF."""
    return f"kid/{fuente}/{sha256}.pdf"


def ahora_iso() -> str:
    """Fecha y hora actual en UTC y formato ISO 8601, p. ej. '2026-11-30T10:15:00+00:00'."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ---------------------------------------------------------------------------
# Metadatos: S3 solo admite texto ASCII en los metadatos de usuario, así que
# "escapamos" los caracteres especiales (tildes, espacios...) con quote().
# ---------------------------------------------------------------------------
CAMPOS_METADATOS = ["fuente", "url_ficha", "url_pdf", "isin_web", "clase_web", "fecha_descarga"]


def a_metadatos_s3(registro: dict) -> dict:
    """Convierte un registro del manifiesto en metadatos válidos para S3 (claves con guiones, valores ASCII)."""
    return {
        campo.replace("_", "-"): quote(str(registro.get(campo) or ""), safe=":/?=&%+.-_~")
        for campo in CAMPOS_METADATOS
    }


def desde_metadatos_s3(metadatos: dict) -> dict:
    """Operación inversa: lee los metadatos de S3 y devuelve un diccionario con los campos originales."""
    resultado = {}
    for campo in CAMPOS_METADATOS:
        valor = unquote(metadatos.get(campo.replace("_", "-"), ""))
        resultado[campo] = valor or None
    return resultado


# ---------------------------------------------------------------------------
# Almacén en el ordenador (para pruebas)
# ---------------------------------------------------------------------------
class AlmacenLocal:
    """Guarda en una carpeta local. Útil para probar el scraper sin tocar AWS."""

    def __init__(self, carpeta: str = "datos"):
        self.raiz = Path(carpeta)
        self.descripcion = f"carpeta local '{self.raiz}/'"

    def existe(self, clave: str) -> bool:
        return (self.raiz / clave).exists()

    def guardar_pdf(self, clave: str, contenido: bytes, registro: dict):
        ruta = self.raiz / clave
        ruta.parent.mkdir(parents=True, exist_ok=True)   # crea las carpetas si no existen
        ruta.write_bytes(contenido)
        # En local no hay "metadatos" como en S3: los guardamos en un .json al lado del PDF
        ruta.with_suffix(".json").write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")

    def guardar_manifiesto(self, nombre: str, lineas: list[dict]):
        ruta = self.raiz / "manifiestos" / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        texto = "".join(json.dumps(linea, ensure_ascii=False) + "\n" for linea in lineas)
        ruta.write_text(texto, encoding="utf-8")
        return str(ruta)


# ---------------------------------------------------------------------------
# Almacén en Amazon S3 (el de verdad)
# ---------------------------------------------------------------------------
class AlmacenS3:
    """Guarda en un bucket de S3. Las credenciales las pone AWS (perfil local o rol OIDC), nunca el código."""

    def __init__(self, bucket: str):
        import boto3                         # solo lo importamos si de verdad usamos S3
        from botocore.exceptions import ClientError

        self.s3 = boto3.client("s3")
        self.bucket = bucket
        self.ClientError = ClientError
        self.descripcion = f"bucket S3 's3://{bucket}/'"

    def existe(self, clave: str) -> bool:
        """head_object pide solo la "cabecera" del objeto: si existe responde, si no da error 404."""
        try:
            self.s3.head_object(Bucket=self.bucket, Key=clave)
            return True
        except self.ClientError as error:
            if error.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def guardar_pdf(self, clave: str, contenido: bytes, registro: dict):
        self.s3.put_object(
            Bucket=self.bucket,
            Key=clave,
            Body=contenido,
            ContentType="application/pdf",
            Metadata=a_metadatos_s3(registro),   # el "de dónde viene y cuándo" viaja con el fichero
        )

    def guardar_manifiesto(self, nombre: str, lineas: list[dict]):
        clave = f"manifiestos/{nombre}"
        texto = "".join(json.dumps(linea, ensure_ascii=False) + "\n" for linea in lineas)
        self.s3.put_object(Bucket=self.bucket, Key=clave, Body=texto.encode("utf-8"),
                           ContentType="application/x-ndjson")
        return f"s3://{self.bucket}/{clave}"
