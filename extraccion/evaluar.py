"""
evaluar.py — Mide la PRECISIÓN de la extracción comparándola con una revisión manual.

Fase del pipeline: 3 (extracción), control de calidad. Es una de las ampliaciones del
enunciado: "medir la precisión con un conjunto de KID revisados a mano".

La idea
-------
El validador de esquema_kid.py comprueba que los datos son *plausibles* (un SRI entre 1 y 7),
pero no que sean *correctos* (que sea el SRI que pone el PDF). Para eso necesitamos la
"verdad": una tabla hecha por personas abriendo los PDF y apuntando los valores reales.

    s3://<bucket>/evaluacion/verdad_manual.csv     <- la tabla revisada a mano (NO va al repo:
                                                      son datos de los KID y el repo es público)

El script compara, campo a campo, lo que dijo el modelo con lo que dice la tabla y calcula
el % de aciertos por campo. Con --modelo se puede evaluar otro modelo y comparar.

Uso:
    python -m extraccion.evaluar                                  # verdad desde S3
    python -m extraccion.evaluar --verdad datos/evaluacion/verdad_manual.csv   # verdad desde un fichero local
"""

import argparse
import csv
import io
import json
import os
import re
import unicodedata

import boto3
from dotenv import load_dotenv

from extraccion.extraer import MODELO_POR_DEFECTO, nombre_corto_modelo

CAMPOS_TEXTO = ["nombre_producto", "nombre_clase", "gestora"]
CAMPOS_NUMERO = ["sri", "periodo_mantenimiento_anios", "gastos_corrientes_pct", "costes_entrada_pct", "costes_salida_pct"]
CAMPOS = ["isin"] + CAMPOS_TEXTO + ["fecha_documento"] + CAMPOS_NUMERO


# ---------------------------------------------------------------------------
# 1) ¿Cuándo consideramos que un valor es "correcto"?
# ---------------------------------------------------------------------------
def normalizar_texto(texto) -> str:
    """
    Pasa un texto a una forma "canónica" para compararlo sin que importen detalles de formato:
    minúsculas, sin tildes, sin signos de puntuación y con espacios simples.
        "Cobas Asset Management, S.G.I.I.C., S.A."  ->  "cobas asset management sgiic sa"
        "Cobas Asset Management SGIIC SA"           ->  "cobas asset management sgiic sa"
    """
    if texto is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))   # quita tildes
    texto = re.sub(r"[^\w\s]", "", texto.lower())                        # quita puntuación
    return " ".join(texto.split())


def es_correcto(campo: str, esperado: str, obtenido) -> bool:
    """
    Compara el valor esperado (de la tabla manual, siempre texto) con el obtenido del modelo.

    * Vacío en la tabla = el dato NO aparece en el KID -> lo correcto es que el modelo diga null.
    * Números: iguales con una tolerancia de 0,005 (1.9 y 1.90 son lo mismo).
    * Textos: iguales tras normalizar (ver normalizar_texto).
    * Fechas e ISIN: iguales exactamente.
    """
    esperado = (esperado or "").strip()
    if esperado == "":
        return obtenido is None or str(obtenido).strip() == ""
    if obtenido is None:
        return False
    if campo in CAMPOS_NUMERO:
        try:
            return abs(float(esperado) - float(obtenido)) < 0.005
        except ValueError:
            return False
    if campo in CAMPOS_TEXTO:
        return normalizar_texto(esperado) == normalizar_texto(obtenido)
    return esperado.upper() == str(obtenido).strip().upper()


# ---------------------------------------------------------------------------
# 2) Evaluar
# ---------------------------------------------------------------------------
def evaluar(verdad: list[dict], extracciones: dict) -> dict:
    """
    Parámetros
    ----------
    verdad : list[dict]
        Filas de la tabla manual (una por KID), con la columna "isin" y los campos.
    extracciones : dict
        {isin: datos extraídos por el modelo}

    Devuelve
    --------
    dict con "por_campo" ({campo: [aciertos, total]}), "errores" (lista) y "sin_extraccion" (ISIN no encontrados)
    """
    por_campo = {campo: [0, 0] for campo in CAMPOS}
    errores, sin_extraccion = [], []
    for fila in verdad:
        isin = fila["isin"].strip().upper()
        datos = extracciones.get(isin)
        if datos is None:
            sin_extraccion.append(isin)
            continue
        for campo in CAMPOS:
            por_campo[campo][1] += 1
            if es_correcto(campo, fila.get(campo), datos.get(campo)):
                por_campo[campo][0] += 1
            else:
                errores.append({"isin": isin, "campo": campo, "esperado": fila.get(campo), "obtenido": datos.get(campo)})
    return {"por_campo": por_campo, "errores": errores, "sin_extraccion": sin_extraccion}


def cargar_extracciones(s3, bucket: str, modelo: str) -> dict:
    """
    Lee de S3 todas las extracciones de un modelo y las indexa por ISIN.
    Usamos el ISIN que mostraba la WEB (isin_web) si existe: así, aunque el modelo se equivoque
    de ISIN, sabemos a qué KID corresponde la extracción.
    """
    extracciones = {}
    prefijo = f"extracciones/{nombre_corto_modelo(modelo)}/"
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefijo):
        for objeto in pagina.get("Contents", []):
            registro = json.loads(s3.get_object(Bucket=bucket, Key=objeto["Key"])["Body"].read())
            isin = (registro.get("isin_web") or registro["datos"].get("isin") or "").upper()
            if isin:
                extracciones[isin] = registro["datos"]
    return extracciones


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Precisión de la extracción frente a una revisión manual")
    parser.add_argument("--modelo", default=os.environ.get("BEDROCK_MODEL_ID") or MODELO_POR_DEFECTO)
    parser.add_argument("--verdad", default=None, help="CSV local con la revisión manual (si no, se lee de S3)")
    args = parser.parse_args()

    bucket = os.environ.get("S3_BUCKET")
    if not bucket:
        raise SystemExit("Falta la variable de entorno S3_BUCKET")
    s3 = boto3.client("s3")

    # --- La "verdad" ---
    if args.verdad:
        with open(args.verdad, encoding="utf-8") as fichero:
            verdad = list(csv.DictReader(fichero))
    else:
        texto = s3.get_object(Bucket=bucket, Key="evaluacion/verdad_manual.csv")["Body"].read().decode("utf-8")
        verdad = list(csv.DictReader(io.StringIO(texto)))

    resultado = evaluar(verdad, cargar_extracciones(s3, bucket, args.modelo))

    # --- Informe ---
    print(f"Modelo evaluado: {args.modelo}")
    print(f"KID revisados a mano: {len(verdad)} | sin extracción todavía: {len(resultado['sin_extraccion'])}\n")
    print("=== RESUMEN ===")
    print(f"{'Campo':<30}{'Aciertos':>10}{'%':>8}")
    total_aciertos = total = 0
    for campo, (aciertos, n) in resultado["por_campo"].items():
        total_aciertos, total = total_aciertos + aciertos, total + n
        porcentaje = f"{100 * aciertos / n:.0f}%" if n else "-"
        print(f"{campo:<30}{aciertos:>5}/{n:<4}{porcentaje:>8}")
    if total:
        print(f"{'TOTAL':<30}{total_aciertos:>5}/{total:<4}{100 * total_aciertos / total:>7.0f}%")

    if resultado["errores"]:
        print("\nErrores (para analizarlos uno a uno):")
        for error in resultado["errores"]:
            print(f"  {error['isin']} · {error['campo']}: esperado «{error['esperado']}», el modelo dijo «{error['obtenido']}»")

    print("\nCómo leerlo: un 100 % en un campo significa que el modelo acertó en todos los KID revisados.")
    print(f"OJO: con {len(verdad)} KID, cada fallo mueve el porcentaje mucho ({100 / max(len(verdad), 1):.0f} puntos):")
    print("es una muestra pequeña, sirve para detectar problemas, no para dar una precisión 'oficial'.")

    s3.put_object(Bucket=bucket, Key=f"evaluacion/resultado_{nombre_corto_modelo(args.modelo)}.json",
                  Body=json.dumps(resultado, ensure_ascii=False, indent=2).encode("utf-8"),
                  ContentType="application/json")


if __name__ == "__main__":
    main()
