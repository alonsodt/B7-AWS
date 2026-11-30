"""
cargar.py — Carga en PostgreSQL las extracciones guardadas en S3, sin crear duplicados.

Fase del pipeline: 4 (base de datos). Va después de extraccion/extraer.py.

Uso:
    python -m base_datos.cargar                  # carga las extracciones del modelo principal
    python -m base_datos.cargar --modelo <id>    # las de otro modelo

Para cada fichero s3://<bucket>/extracciones/<modelo>/<sha256>.json:
    1. "Upsert" en `documentos` usando la huella SHA-256 como identificador único.
    2. "Upsert" en `kid` usando el id del documento como identificador único.

¿Qué es un "upsert"?
--------------------
Una mezcla de UPDATE + INSERT: "inserta la fila; y si ya existe una con la misma clave única,
actualízala en vez de dar error o duplicarla". En PostgreSQL se escribe:

    INSERT INTO tabla (...) VALUES (...)
    ON CONFLICT (columna_unica) DO UPDATE SET ...

Por eso podemos lanzar este script las veces que queramos: la segunda vez no añade filas,
solo actualiza las que ya había. Es justo el requisito "evitar duplicados si un documento se
procesa dos veces". El resumen final lo demuestra contando filas antes y después.
"""

import argparse
import json
import os

import boto3

from base_datos.db import BaseDatos
from extraccion.extraer import MODELO_POR_DEFECTO, nombre_corto_modelo
from dotenv import load_dotenv

# --- SQL del upsert de documentos ---
# RETURNING devuelve el id de la fila (nueva o ya existente) para usarlo en la tabla kid.
# "(xmax = 0) AS insertado" es un truco de PostgreSQL: xmax vale 0 solo si la fila se acaba
# de INSERTAR; si se ha ACTUALIZADO, vale otra cosa. Así sabemos qué ha pasado.
SQL_DOCUMENTO = """
INSERT INTO documentos (sha256, fuente, url_ficha, url_pdf, clave_s3, isin_web, clase_web, fecha_descarga)
VALUES (:sha256, :fuente, :url_ficha, :url_pdf, :clave_s3, :isin_web, :clase_web,
        CAST(:fecha_descarga AS TIMESTAMPTZ))
ON CONFLICT (sha256) DO UPDATE SET
    url_ficha = EXCLUDED.url_ficha,
    url_pdf   = EXCLUDED.url_pdf
RETURNING id, (xmax = 0) AS insertado
"""

# --- SQL del upsert de la extracción ---
# EXCLUDED.<columna> significa "el valor que intentaba insertar y ha chocado".
SQL_KID = """
INSERT INTO kid (documento_id, isin, nombre_producto, nombre_clase, gestora, fecha_documento, sri,
                 periodo_mantenimiento_anios, gastos_corrientes_pct, costes_entrada_pct, costes_salida_pct,
                 revisar, avisos, evidencias, modelo_bedrock, tokens_entrada, tokens_salida, extraido_en)
VALUES (:documento_id, :isin, :nombre_producto, :nombre_clase, :gestora, CAST(:fecha_documento AS DATE), :sri,
        :periodo, :gastos, :entrada, :salida,
        :revisar, :avisos, CAST(:evidencias AS JSONB), :modelo, :tokens_entrada, :tokens_salida, CAST(:extraido_en AS TIMESTAMPTZ))
ON CONFLICT (documento_id) DO UPDATE SET
    isin = EXCLUDED.isin,
    nombre_producto = EXCLUDED.nombre_producto,
    nombre_clase = EXCLUDED.nombre_clase,
    gestora = EXCLUDED.gestora,
    fecha_documento = EXCLUDED.fecha_documento,
    sri = EXCLUDED.sri,
    periodo_mantenimiento_anios = EXCLUDED.periodo_mantenimiento_anios,
    gastos_corrientes_pct = EXCLUDED.gastos_corrientes_pct,
    costes_entrada_pct = EXCLUDED.costes_entrada_pct,
    costes_salida_pct = EXCLUDED.costes_salida_pct,
    revisar = EXCLUDED.revisar,
    avisos = EXCLUDED.avisos,
    evidencias = EXCLUDED.evidencias,
    modelo_bedrock = EXCLUDED.modelo_bedrock,
    tokens_entrada = EXCLUDED.tokens_entrada,
    tokens_salida = EXCLUDED.tokens_salida,
    extraido_en = EXCLUDED.extraido_en,
    cargado_en = now()
RETURNING (xmax = 0) AS insertado
"""


def a_numero(valor):
    """Asegura que los números se envían como float (o None). Un 0 entero también vale como 0.0."""
    return None if valor is None else float(valor)


def cargar_registro(bd: BaseDatos, registro: dict) -> tuple[bool, bool]:
    """
    Inserta/actualiza un registro de extracción. Devuelve (documento_nuevo, kid_nuevo).
    """
    fila = bd.ejecutar(SQL_DOCUMENTO, {
        "sha256": registro["sha256"],
        "fuente": registro.get("fuente") or "desconocida",
        "url_ficha": registro.get("url_ficha"),
        "url_pdf": registro.get("url_pdf") or "",
        "clave_s3": registro["clave_pdf"],
        "isin_web": registro.get("isin_web"),
        "clase_web": registro.get("clase_web"),
        "fecha_descarga": registro.get("fecha_descarga") or registro["fecha_extraccion"],
    })[0]

    datos = registro["datos"]
    avisos = registro.get("avisos") or []
    fila_kid = bd.ejecutar(SQL_KID, {
        "documento_id": fila["id"],
        "isin": datos.get("isin"),
        "nombre_producto": datos.get("nombre_producto"),
        "nombre_clase": datos.get("nombre_clase"),
        "gestora": datos.get("gestora"),
        "fecha_documento": datos.get("fecha_documento"),
        "sri": datos.get("sri"),
        "periodo": a_numero(datos.get("periodo_mantenimiento_anios")),
        "gastos": a_numero(datos.get("gastos_corrientes_pct")),
        "entrada": a_numero(datos.get("costes_entrada_pct")),
        "salida": a_numero(datos.get("costes_salida_pct")),
        "revisar": bool(avisos),
        "avisos": " | ".join(avisos) if avisos else None,
        # Las evidencias viajan como texto JSON y PostgreSQL las convierte a JSONB (CAST en el SQL)
        "evidencias": json.dumps(registro["evidencias"], ensure_ascii=False) if registro.get("evidencias") else None,
        "modelo": registro.get("modelo"),
        "tokens_entrada": registro.get("tokens_entrada"),
        "tokens_salida": registro.get("tokens_salida"),
        "extraido_en": registro.get("fecha_extraccion"),
    })[0]
    return fila["insertado"], fila_kid["insertado"]


def contar(bd: BaseDatos) -> dict:
    """Número de filas en cada tabla (para el resumen de antes/después)."""
    fila = bd.ejecutar("SELECT (SELECT COUNT(*) FROM documentos) AS documentos, (SELECT COUNT(*) FROM kid) AS kid")[0]
    return fila


def main():
    # Lee el fichero .env (si existe) para poder ejecutar en local. En GitHub Actions no hay .env
    # y las variables vienen del propio workflow.
    load_dotenv()
    parser = argparse.ArgumentParser(description="Carga de extracciones en PostgreSQL")
    parser.add_argument("--modelo", default=os.environ.get("BEDROCK_MODEL_ID") or MODELO_POR_DEFECTO)
    args = parser.parse_args()

    bucket = os.environ.get("S3_BUCKET")
    if not bucket:
        raise SystemExit("Falta la variable de entorno S3_BUCKET. Revisa tu .env")

    s3 = boto3.client("s3")
    bd = BaseDatos()
    prefijo = f"extracciones/{nombre_corto_modelo(args.modelo)}/"

    antes = contar(bd)
    print(f"Filas ANTES de cargar: {antes}")

    nuevos, actualizados, errores = 0, 0, 0
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefijo):
        for objeto in pagina.get("Contents", []):
            registro = json.loads(s3.get_object(Bucket=bucket, Key=objeto["Key"])["Body"].read())
            try:
                _, kid_nuevo = cargar_registro(bd, registro)
            except Exception as error:
                errores += 1
                print(f"  [ERROR] {objeto['Key']}: {error}")
                continue
            if kid_nuevo:
                nuevos += 1
            else:
                actualizados += 1

    despues = contar(bd)
    print(f"Filas DESPUÉS de cargar: {despues}")
    print(f"\nExtracciones insertadas: {nuevos} | actualizadas (ya existían): {actualizados} | errores: {errores}")
    if actualizados and despues["kid"] == antes["kid"] + nuevos:
        print("-> Las que ya existían se han ACTUALIZADO, no duplicado: el número de filas solo crece con las nuevas.")


if __name__ == "__main__":
    main()
