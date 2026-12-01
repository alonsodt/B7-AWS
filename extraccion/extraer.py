"""
extraer.py — Extrae los campos del Anexo A de cada KID usando un modelo de Amazon Bedrock.

Fase del pipeline: 3 (extracción con IA). Va después de scraper/capturar.py y antes de
base_datos/cargar.py.

Uso (desde la raíz del repositorio, con credenciales de AWS y el .env relleno):
    python -m extraccion.extraer                     # todos los PDF de S3 que aún no estén extraídos
    python -m extraccion.extraer --max 2             # prueba con solo 2 PDF (¡hazlo primero!)
    python -m extraccion.extraer --modelo <id>       # con otro modelo (para comparar modelos)
    python -m extraccion.extraer --forzar            # vuelve a extraer aunque ya exista el resultado

Qué hace con cada PDF de s3://<bucket>/kid/:
    1. Lo descarga de S3 junto con sus metadatos (fuente, URL, ISIN según la web...).
    2. Se lo envía a Bedrock con la Converse API y una SALIDA ESTRUCTURADA (nuestro esquema JSON).
    3. Valida la respuesta en Python (rangos, campos imprescindibles, ISIN de la web vs. ISIN del PDF).
    4. Guarda el resultado en s3://<bucket>/extracciones/<modelo>/<sha256>.json

La regla clave del enunciado: salidas estructuradas
--------------------------------------------------
No le pedimos al modelo en el prompt "devuélveme un JSON" (eso está PROHIBIDO por el enunciado).
Le pasamos el esquema en el parámetro `outputConfig.textFormat` de la Converse API. Con eso,
Bedrock RESTRINGE lo que el modelo puede generar: la respuesta cumple el esquema por
construcción (claves exactas, tipos correctos, sin texto extra).
Por eso, al final, hacer json.loads() de la respuesta es seguro: no estamos "adivinando" el
formato de un texto libre, estamos leyendo un JSON que Bedrock garantiza válido.
"""

import argparse
import json
import os
import time
from datetime import datetime, timezone

import boto3
from botocore.config import Config

from extraccion.esquema_kid import ESQUEMA_BEDROCK, validar_kid, verificar_evidencias
from scraper.almacen import desde_metadatos_s3
from dotenv import load_dotenv

# Modelo por defecto: Kimi K3.1 (Moonshot AI) a través del "perfil de inferencia" global (prefijo
# "global."): Bedrock solo lo ofrece así, y reparte las peticiones entre regiones de todo el mundo.
# Por qué Kimi y no Claude: los modelos de Anthropic se contratan por AWS Marketplace, que exige una
# tarjeta en la cuenta; Kimi lo sirve AWS directamente y se paga con los créditos (ver D-014).
# Se puede cambiar con la variable BEDROCK_MODEL_ID o --modelo (p. ej. "eu.anthropic.claude-haiku-4-5-20251001-v1:0").
MODELO_POR_DEFECTO = "global.moonshotai.kimi-k3.1"

# Instrucciones para el modelo ("system prompt"). Fíjate en que NO hablan del formato de salida:
# de eso se encarga el esquema. Aquí solo explicamos QUÉ buscar y las reglas de negocio.
INSTRUCCIONES = """Eres un analista que lee Documentos de Datos Fundamentales (KID / DFI / PRIIP) de fondos de inversión.
Extrae del documento adjunto los campos pedidos siguiendo estas reglas:
- Usa SOLO información que aparezca en el documento. Si un dato no aparece, pon null. No lo deduzcas ni lo inventes.
- isin: el ISIN de la clase concreta a la que se refiere el documento.
- nombre_producto: el nombre del fondo tal como aparece, sin la clase. nombre_clase: la clase o serie si se menciona.
- gestora: la sociedad gestora o productor del PRIIP.
- fecha_documento: la fecha de validez o elaboración del documento, en formato AAAA-MM-DD.
- sri: el número (1 a 7) marcado en el indicador resumido de riesgo.
- periodo_mantenimiento_anios: el período de mantenimiento recomendado, en años.
- gastos_corrientes_pct: "comisiones de gestión y otros costes administrativos o de funcionamiento", en % anual.
- costes_entrada_pct y costes_salida_pct: en %. Si el documento dice expresamente que no hay (0 %), pon 0.
- Los porcentajes van como número en puntos porcentuales: "1,25 %" -> 1.25.
- En cada campo <campo>_evidencia copia, sin cambiar nada, el fragmento del documento (máximo 15 palabras)
  donde aparece ese dato. Si el campo es null, su evidencia es la cadena vacía ""."""


# ---------------------------------------------------------------------------
# 1) Llamada a Bedrock
# ---------------------------------------------------------------------------
def crear_cliente_bedrock():
    """
    Crea el cliente de Bedrock Runtime.

    read_timeout alto: la PRIMERA vez que Bedrock ve un esquema nuevo lo "compila" y puede
    tardar hasta ~90 segundos (lo dice su documentación). Las siguientes veces es rápido.
    """
    configuracion = Config(read_timeout=300, retries={"max_attempts": 5, "mode": "adaptive"})
    return boto3.client("bedrock-runtime", config=configuracion)


def extraer_de_pdf(cliente, modelo: str, contenido_pdf: bytes, texto_pdf: str | None = None) -> dict:
    """
    Envía un KID a Bedrock y devuelve los campos extraídos y el consumo de tokens.

    Dos formas de enviar el documento:
      - texto_pdf = None  -> se envía el PDF tal cual (bloque "document"). Los modelos Claude lo leen
                             entero, tablas incluidas.
      - texto_pdf = "..." -> se envía el TEXTO del PDF. Para modelos que no aceptan PDF (p. ej. Kimi);
                             es lo que hacía el profesor en el taller (PDF -> texto -> modelo).

    Devuelve
    --------
    dict con:
        "datos":          los campos del KID y sus evidencias (cumple ESQUEMA_BEDROCK)
        "tokens_entrada": tokens que ha "leído" el modelo (PDF + instrucciones)
        "tokens_salida":  tokens que ha "escrito" (la respuesta)
    """
    respuesta = cliente.converse(
        modelId=modelo,
        system=[{"text": INSTRUCCIONES}],
        messages=[{
            "role": "user",
            "content": [
                # Opción 1: el PDF va como un bloque "document" y el modelo lo lee directamente.
                # Opción 2: va el texto del PDF como un bloque de texto normal.
                {"document": {"format": "pdf", "name": "KID", "source": {"bytes": contenido_pdf}}}
                if texto_pdf is None
                else {"text": "Texto del KID (extraído del PDF):\n\n" + texto_pdf},
                {"text": "Extrae los campos de este KID."},
            ],
        }],
        # maxTokens: de sobra para 10 campos + 10 evidencias. Si se quedara corto, el JSON saldría cortado.
        # (8000 por si el modelo "razona" antes de responder: ese razonamiento también gasta tokens)
        # NO fijamos "temperature" (la aleatoriedad): los modelos que razonan, como Kimi K3.1, la
        # rechazan ("This model doesn't support the temperature field"). La salida estructurada ya
        # obliga al formato, y la evaluación mide si los VALORES son correctos.
        inferenceConfig={"maxTokens": 8000},
        # ⭐ SALIDA ESTRUCTURADA: el esquema va aquí (como texto JSON), no en el prompt.
        outputConfig={
            "textFormat": {
                "type": "json_schema",
                "structure": {
                    "jsonSchema": {
                        "schema": json.dumps(ESQUEMA_BEDROCK),   # 10 campos + sus evidencias
                        "name": "campos_kid",
                        "description": "Campos mínimos del Anexo A de un KID de un fondo de inversión",
                    }
                },
            }
        },
    )

    # Si el modelo se quedó sin tokens, el JSON estaría incompleto: mejor fallar con un mensaje claro.
    if respuesta.get("stopReason") == "max_tokens":
        raise RuntimeError("La respuesta se cortó por falta de tokens (sube maxTokens)")

    # La respuesta viene en output.message.content: una lista de bloques; buscamos el de texto.
    bloques = respuesta["output"]["message"]["content"]
    texto = next(bloque["text"] for bloque in bloques if "text" in bloque)

    return {
        "datos": json.loads(texto),   # seguro: Bedrock garantiza que cumple el esquema (ver docstring)
        "tokens_entrada": respuesta["usage"]["inputTokens"],
        "tokens_salida": respuesta["usage"]["outputTokens"],
    }


# ---------------------------------------------------------------------------
# 2) Comprobaciones extra que solo podemos hacer nosotros
# ---------------------------------------------------------------------------
def texto_de_pdf(contenido_pdf: bytes) -> str:
    """
    Saca el texto del PDF con pypdf, para poder buscar en él las evidencias del modelo.

    No lo usamos para extraer (eso lo hace Bedrock leyendo el PDF entero, tablas incluidas):
    solo para comprobar que las frases que cita el modelo existen de verdad en el documento.
    """
    import io

    from pypdf import PdfReader  # pip install pypdf

    lector = PdfReader(io.BytesIO(contenido_pdf))
    # Algunas páginas (p. ej. solo imágenes) devuelven None: las cambiamos por texto vacío
    return "\n".join(pagina.extract_text() or "" for pagina in lector.pages)


def comprobar_contra_web(datos: dict, origen: dict) -> list[str]:
    """
    Compara lo que dice el PDF con lo que decía la web. Es una validación "gratis":
    el ISIN aparece en la web de la gestora y en el PDF; si no coinciden, algo va mal
    (el modelo se ha equivocado o la web enlaza el PDF de otra clase).
    """
    avisos = []
    isin_web = origen.get("isin_web")
    if isin_web and datos.get("isin") and datos["isin"] != isin_web:
        avisos.append(f"ISIN distinto: el PDF dice {datos['isin']} y la web {isin_web}")
    return avisos


# ---------------------------------------------------------------------------
# 3) Recorrer los PDF de S3
# ---------------------------------------------------------------------------
def nombre_corto_modelo(modelo: str) -> str:
    """Convierte el id del modelo en un nombre válido de carpeta (sin ':' ni '/')."""
    return modelo.replace(":", "-").replace("/", "-")


def listar_pdfs(s3, bucket: str) -> list[str]:
    """Devuelve las claves de todos los PDF bajo kid/. Usa un "paginador" porque S3 devuelve máx. 1000 por página."""
    claves = []
    for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="kid/"):
        for objeto in pagina.get("Contents", []):
            if objeto["Key"].endswith(".pdf"):
                claves.append(objeto["Key"])
    return sorted(claves)


def existe(s3, bucket: str, clave: str) -> bool:
    try:
        s3.head_object(Bucket=bucket, Key=clave)
        return True
    except s3.exceptions.ClientError:
        return False


def main():
    # Lee el fichero .env (si existe) para poder ejecutar en local. En GitHub Actions no hay .env
    # y las variables vienen del propio workflow.
    load_dotenv()
    parser = argparse.ArgumentParser(description="Extracción de campos de KIDs con Amazon Bedrock")
    parser.add_argument("--modelo", default=os.environ.get("BEDROCK_MODEL_ID") or MODELO_POR_DEFECTO)
    parser.add_argument("--max", type=int, default=None, help="máximo de PDF a procesar (pruebas)")
    parser.add_argument("--forzar", action="store_true", help="re-extraer aunque ya exista el resultado")
    args = parser.parse_args()

    bucket = os.environ.get("S3_BUCKET")
    if not bucket:
        raise SystemExit("Falta la variable de entorno S3_BUCKET. Revisa tu .env")

    s3 = boto3.client("s3")
    bedrock = crear_cliente_bedrock()
    carpeta = f"extracciones/{nombre_corto_modelo(args.modelo)}"
    # Los modelos de Anthropic (Claude) aceptan el PDF directamente; al resto le mandamos el texto.
    acepta_pdf = "anthropic" in args.modelo
    print(f"Modelo: {args.modelo} (se le envía {'el PDF' if acepta_pdf else 'el texto del PDF'})")
    print(f"Resultados en: s3://{bucket}/{carpeta}/\n")

    pdfs = listar_pdfs(s3, bucket)
    print(f"PDF en el bucket: {len(pdfs)}")

    procesados, saltados, con_avisos, fallidos = 0, 0, 0, 0
    tokens_entrada, tokens_salida, segundos_total = 0, 0, 0.0

    for clave in pdfs:
        # --max cuenta los INTENTOS (bien o mal), no solo los aciertos: si Bedrock falla,
        # no queremos que siga probando con todos los PDF del bucket.
        if args.max is not None and procesados + fallidos >= args.max:
            break
        sha256 = clave.rsplit("/", 1)[-1].removesuffix(".pdf")
        clave_resultado = f"{carpeta}/{sha256}.json"

        # No repetimos trabajo (ni gastamos dinero) si este PDF ya está extraído con este modelo
        if not args.forzar and existe(s3, bucket, clave_resultado):
            saltados += 1
            continue

        objeto = s3.get_object(Bucket=bucket, Key=clave)
        contenido = objeto["Body"].read()
        origen = desde_metadatos_s3(objeto.get("Metadata", {}))

        # El texto del PDF lo necesitamos siempre (para comprobar las evidencias) y, con modelos
        # que no son Claude, también para enviarlo en lugar del PDF.
        texto = texto_de_pdf(contenido)
        inicio = time.time()
        try:
            resultado = extraer_de_pdf(bedrock, args.modelo, contenido,
                                       texto_pdf=None if acepta_pdf else texto)
        except Exception as error:
            fallidos += 1
            print(f"  [ERROR] {clave}: {error}")
            continue
        segundos = round(time.time() - inicio, 1)

        # Separamos datos y evidencias, y comprobamos que cada evidencia está en el texto del PDF
        datos, evidencias, avisos_evidencias = verificar_evidencias(resultado["datos"], texto)
        avisos = validar_kid(datos) + comprobar_contra_web(datos, origen) + avisos_evidencias

        registro = {
            "sha256": sha256,
            "clave_pdf": clave,
            **origen,                                  # fuente, url_pdf, url_ficha, isin_web, clase_web, fecha_descarga
            "modelo": args.modelo,
            "fecha_extraccion": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "segundos": segundos,
            "tokens_entrada": resultado["tokens_entrada"],
            "tokens_salida": resultado["tokens_salida"],
            "avisos": avisos,
            "datos": datos,
            "evidencias": evidencias,
        }
        s3.put_object(Bucket=bucket, Key=clave_resultado, ContentType="application/json",
                      Body=json.dumps(registro, ensure_ascii=False, indent=2).encode("utf-8"))

        procesados += 1
        tokens_entrada += resultado["tokens_entrada"]
        tokens_salida += resultado["tokens_salida"]
        segundos_total += segundos
        if avisos:
            con_avisos += 1
        d = datos
        print(f"  [{'AVISO' if avisos else 'OK':>5}] {d.get('isin')} | SRI {d.get('sri')} | "
              f"gastos {d.get('gastos_corrientes_pct')} % | {segundos}s" + (f" | {'; '.join(avisos)}" if avisos else ""))

    # --- Resumen e interpretación ---
    print("\n=== RESUMEN ===")
    print(f"Procesados: {procesados} | ya estaban: {saltados} | con avisos: {con_avisos} | fallidos: {fallidos}")
    if procesados:
        print(f"Tokens: {tokens_entrada} de entrada y {tokens_salida} de salida "
              f"(media por KID: {tokens_entrada // procesados} / {tokens_salida // procesados})")
        print(f"Tiempo medio por KID: {segundos_total / procesados:.1f} s")
        print("-> Tokens de ENTRADA = lo que lee el modelo (el KID). Tokens de SALIDA = lo que escribe: los 10")
        print("   campos con sus evidencias y, si el modelo 'razona' antes de responder (como Kimi), también ese")
        print("   razonamiento. Por eso con Kimi puede haber más tokens de salida que de entrada.")
    if con_avisos:
        print("-> Los KID con avisos hay que revisarlos a mano antes de fiarse de ellos.")
    # Si TODO ha fallado, terminamos con error para que el workflow salga en rojo y se note
    # (si no, GitHub lo marcaría en verde aunque no se haya extraído nada).
    if fallidos and not procesados:
        raise SystemExit(f"ERROR: han fallado los {fallidos} PDF intentados y no se ha extraído ninguno. "
                         "Lee el primer [ERROR] de arriba: suele ser falta de acceso al modelo o un parámetro que no admite.")


if __name__ == "__main__":
    main()
