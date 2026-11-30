"""
capturar.py — Script principal de captura: busca los KID, los descarga y los guarda.

Fases del pipeline: 1 (captura) y 2 (almacenamiento).

Uso (desde la raíz del repositorio):
    python -m scraper.capturar --destino local                 # prueba en el ordenador -> datos/
    python -m scraper.capturar --destino s3                    # el de verdad -> bucket S3_BUCKET
    python -m scraper.capturar --destino local --fuentes cobas --max-por-fuente 3

Qué hace, paso a paso, para cada gestora:
    1. Busca los enlaces a los KID con su receta de fuentes.py.
    2. Para cada enlace: comprueba robots.txt -> descarga -> comprueba que es un PDF ->
       calcula su huella SHA-256 -> lo guarda si no lo teníamos ya.
    3. Apunta en el manifiesto qué pasó con cada uno.
Al final imprime un resumen por gestora.
"""

import argparse
import os
from collections import Counter

from scraper.almacen import AlmacenLocal, AlmacenS3, ahora_iso, calcular_sha256, clave_pdf
from scraper.fuentes import FUENTES
from scraper.red import USER_AGENT, Navegador
from scraper.robots import ComprobadorRobots
from dotenv import load_dotenv


def procesar_kid(kid: dict, navegador, robots, almacen) -> dict:
    """
    Procesa UN enlace a un KID y devuelve la línea del manifiesto con lo que ha pasado.

    El campo "estado" puede ser:
        "nuevo"          -> descargado y guardado por primera vez
        "ya_existia"     -> descargado, pero ese mismo PDF (misma huella) ya estaba guardado
        "bloqueado_robots" -> robots.txt no permite descargarlo: lo respetamos y no lo bajamos
        "no_es_pdf"      -> la URL no devolvió un PDF (p. ej. una página de error)
        "error"          -> fallo de red u otro problema
    """
    registro = dict(kid)                      # copiamos para no modificar el original
    registro["fecha_descarga"] = ahora_iso()

    # --- 1) ¿Nos deja robots.txt? ---
    if not robots.puede_descargar(kid["url_pdf"]):
        registro["estado"] = "bloqueado_robots"
        return registro

    # --- 2) Descargar ---
    try:
        respuesta = navegador.obtener(kid["url_pdf"])
        respuesta.raise_for_status()
    except Exception as error:               # cualquier fallo: lo apuntamos y seguimos con el siguiente
        registro["estado"] = "error"
        registro["detalle"] = str(error)[:300]
        return registro

    contenido = respuesta.content
    # Todo PDF empieza por los bytes "%PDF". Si no, nos han devuelto otra cosa (HTML de error, etc.)
    if not contenido.startswith(b"%PDF"):
        registro["estado"] = "no_es_pdf"
        return registro

    # --- 3) Huella y guardado (sin duplicar) ---
    registro["sha256"] = calcular_sha256(contenido)
    registro["tamano_bytes"] = len(contenido)
    registro["clave"] = clave_pdf(kid["fuente"], registro["sha256"])

    if almacen.existe(registro["clave"]):
        registro["estado"] = "ya_existia"
    else:
        almacen.guardar_pdf(registro["clave"], contenido, registro)
        registro["estado"] = "nuevo"
    return registro


def main():
    # Lee el fichero .env (si existe) para poder ejecutar en local. En GitHub Actions no hay .env
    # y las variables vienen del propio workflow.
    load_dotenv()
    # --- Argumentos de la línea de comandos ---
    parser = argparse.ArgumentParser(description="Captura de KIDs de gestoras de fondos")
    parser.add_argument("--destino", choices=["local", "s3"], default="local",
                        help="dónde guardar los PDF (por defecto: local)")
    parser.add_argument("--fuentes", nargs="+", choices=sorted(FUENTES), default=sorted(FUENTES),
                        help="gestoras a procesar (por defecto: todas)")
    parser.add_argument("--max-por-fuente", type=int, default=None,
                        help="límite de KID por gestora (útil para pruebas rápidas)")
    args = parser.parse_args()

    # --- Preparar el almacén ---
    if args.destino == "s3":
        bucket = os.environ.get("S3_BUCKET")
        if not bucket:
            raise SystemExit("Falta la variable de entorno S3_BUCKET (nombre del bucket). Revisa tu .env")
        almacen = AlmacenS3(bucket)
    else:
        almacen = AlmacenLocal("datos")
    print(f"Destino: {almacen.descripcion}\n")

    navegador = Navegador()
    robots = ComprobadorRobots(USER_AGENT)
    manifiesto = []

    # --- Recorrer las gestoras ---
    for nombre in args.fuentes:
        print(f"=== {nombre.upper()} ===")
        try:
            kids = FUENTES[nombre](navegador)
        except Exception as error:
            # Si la web ha cambiado o no responde, avisamos pero seguimos con las demás gestoras
            print(f"  ERROR buscando enlaces en {nombre}: {error}\n")
            continue

        if not kids:
            print(f"  ⚠ No se ha encontrado ningún KID en {nombre}: ¿ha cambiado la web? Revisa fuentes.py\n")
            continue
        if args.max_por_fuente:
            kids = kids[: args.max_por_fuente]
        print(f"  Enlaces a KID encontrados: {len(kids)}")

        for kid in kids:
            registro = procesar_kid(kid, navegador, robots, almacen)
            manifiesto.append(registro)
            etiqueta = registro.get("clase_web") or ""
            print(f"  [{registro['estado']:>16}] {registro.get('isin_web') or '¿ISIN?'} {etiqueta}  {kid['url_pdf'][-60:]}")
        print()

    # --- Guardar el manifiesto ---
    nombre_manifiesto = ahora_iso().replace(":", "-") + ".jsonl"
    ubicacion = almacen.guardar_manifiesto(nombre_manifiesto, manifiesto)

    # --- Resumen ---
    print("=== RESUMEN ===")
    print(f"{'Fuente':<12}{'Enlaces':>9}{'Nuevos':>8}{'Ya había':>10}{'Robots':>8}{'Errores':>9}")
    for nombre in args.fuentes:
        estados = Counter(r["estado"] for r in manifiesto if r["fuente"] == nombre)
        errores = estados["error"] + estados["no_es_pdf"]
        print(f"{nombre:<12}{sum(estados.values()):>9}{estados['nuevo']:>8}{estados['ya_existia']:>10}"
              f"{estados['bloqueado_robots']:>8}{errores:>9}")
    guardados = sum(1 for r in manifiesto if r["estado"] in ("nuevo", "ya_existia"))
    print(f"\nPDF disponibles en el almacén tras esta ejecución: {guardados}")
    print(f"Peticiones HTTP realizadas: {navegador.peticiones_hechas}")
    print(f"Manifiesto: {ubicacion}")

    # Interpretación rápida, en lenguaje llano
    fuentes_con_pdf = {r["fuente"] for r in manifiesto if r["estado"] in ("nuevo", "ya_existia")}
    if guardados >= 15 and len(fuentes_con_pdf) >= 2:
        print(f"-> Cumplimos el mínimo del enunciado: {guardados} documentos (>= 15) de "
              f"{len(fuentes_con_pdf)} fuentes (>= 2).")
    else:
        print(f"-> En ESTA ejecución hay {guardados} documentos de {len(fuentes_con_pdf)} fuente(s). "
              "El enunciado pide al menos 15 de 2 fuentes en total.")
    bloqueados = sum(1 for r in manifiesto if r["estado"] == "bloqueado_robots")
    if bloqueados:
        print(f"-> {bloqueados} KID no se han descargado porque robots.txt no lo permite (lo respetamos, ver D-006).")


if __name__ == "__main__":
    main()
