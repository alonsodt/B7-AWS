"""
main.py — API HTTP de solo lectura sobre los datos de los KID.

Fase del pipeline: 5 (API). La usa la aplicación Streamlit (app/app.py) y cualquiera que
quiera consultar los datos. Es, junto con la app, la ÚNICA puerta pública a los datos.

Cómo funciona en AWS
--------------------
    Internet --HTTPS--> Function URL --> Lambda (este código) --Data API--> Aurora PostgreSQL

* FastAPI: librería para crear APIs. Cada función decorada con @app.get("/ruta") responde
  a esa URL. Además genera sola una página de documentación interactiva en /docs.
* Lambda: AWS ejecuta este código solo cuando llega una petición (pagamos por uso).
* Mangum: "traductor" entre el formato de evento de Lambda y FastAPI (que espera un servidor web).

Probar en local (sin AWS, solo para ver la documentación):
    pip install fastapi uvicorn
    uvicorn api.main:app --reload     ->  abrir http://127.0.0.1:8000/docs
(Las rutas que consultan la base de datos fallarán sin las variables DB_* y credenciales.)
"""

import json
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from mangum import Mangum

from base_datos.db import BaseDatos

app = FastAPI(
    title="API de KIDs de fondos de inversión",
    description=(
        "Datos extraídos con IA (Amazon Bedrock) de los Documentos de Datos Fundamentales (KID) "
        "publicados por gestoras españolas. Práctica B7 del máster. Solo lectura."
    ),
    version="1.0.0",
)

# ---------------------------------------------------------------------------
# Conexión con la base de datos
# ---------------------------------------------------------------------------
# Guardamos el objeto BaseDatos en una variable global: Lambda reutiliza el mismo "contenedor"
# entre peticiones seguidas, así que solo lo creamos la primera vez ("arranque en frío").
_bd = None


def obtener_bd() -> BaseDatos:
    """
    Devuelve la conexión a la base de datos. FastAPI la "inyecta" en cada ruta con Depends().
    Ventaja: en los tests podemos sustituirla por una base de datos falsa (ver tests/test_api.py).
    """
    global _bd
    if _bd is None:
        _bd = BaseDatos()
    return _bd


# Columnas que devolvemos de cada fondo (las de la vista kid_actual de schema.sql)
COLUMNAS = """isin, nombre_producto, nombre_clase, gestora, fecha_documento, sri,
              periodo_mantenimiento_anios, gastos_corrientes_pct, costes_entrada_pct, costes_salida_pct,
              revisar, avisos, fuente, url_pdf, fecha_descarga, modelo_bedrock"""


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------
@app.get("/", summary="Bienvenida")
def raiz():
    """Indica qué rutas hay disponibles."""
    return {
        "mensaje": "API de KIDs de fondos (práctica B7). Documentación interactiva en /docs",
        "rutas": ["/health", "/fondos", "/fondos/{isin}", "/estadisticas", "/documentos"],
    }


@app.get("/health", summary="Comprobar que la API está viva")
def salud():
    """No toca la base de datos: sirve para saber si la Lambda responde."""
    return {"ok": True}


@app.get("/fondos", summary="Lista de fondos (última versión de cada KID)")
def listar_fondos(
    gestora: Optional[str] = Query(None, description="Filtra por gestora (basta con parte del nombre, p. ej. 'cobas')"),
    sri: Optional[int] = Query(None, ge=1, le=7, description="Filtra por indicador de riesgo exacto (1-7)"),
    solo_revisados: bool = Query(False, description="Si es true, excluye los KID marcados para revisión manual"),
    bd: BaseDatos = Depends(obtener_bd),
):
    """
    Devuelve una fila por clase de fondo (ISIN), con los campos del Anexo A.
    Los filtros se pasan como parámetros: /fondos?gestora=cobas&sri=4
    """
    # Construimos el WHERE poco a poco según los filtros que lleguen.
    # Los valores SIEMPRE van como parámetros (:gestora), nunca pegados al texto del SQL.
    condiciones, valores = [], {}
    if gestora:
        condiciones.append("gestora ILIKE :gestora")          # ILIKE = LIKE sin distinguir mayúsculas
        valores["gestora"] = f"%{gestora}%"
    if sri is not None:
        condiciones.append("sri = :sri")
        valores["sri"] = sri
    if solo_revisados:
        condiciones.append("revisar = FALSE")
    where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""

    filas = bd.ejecutar(f"SELECT {COLUMNAS} FROM kid_actual {where} ORDER BY gestora, nombre_producto, nombre_clase",
                        valores)
    return {"total": len(filas), "fondos": filas}


@app.get("/fondos/{isin}", summary="Detalle de un fondo por ISIN")
def detalle_fondo(isin: str, bd: BaseDatos = Depends(obtener_bd)):
    """Todos los campos de un ISIN concreto. Responde 404 si no existe."""
    filas = bd.ejecutar(f"SELECT {COLUMNAS}, evidencias FROM kid_actual WHERE isin = :isin", {"isin": isin.upper()})
    if not filas:
        raise HTTPException(status_code=404, detail=f"No hay ningún KID con ISIN {isin}")
    fondo = filas[0]
    # Las evidencias llegan como texto JSON: las convertimos en diccionario para devolverlas
    # anidadas ({"sri": {"texto": "...", "encontrada": true}, ...}). Solo en el detalle, no en
    # /fondos, para que la lista no pese demasiado.
    if fondo.get("evidencias"):
        fondo["evidencias"] = json.loads(fondo["evidencias"])
    return fondo


@app.get("/estadisticas", summary="Resumen agregado")
def estadisticas(bd: BaseDatos = Depends(obtener_bd)):
    """
    Cifras resumen para el dashboard: por gestora (nº de clases, SRI medio, gastos medios)
    y cuántas clases hay en cada nivel de riesgo.
    """
    por_gestora = bd.ejecutar("""
        SELECT gestora,
               COUNT(*)                                  AS clases,
               ROUND(AVG(sri)::numeric, 2)::float8       AS sri_medio,
               ROUND(AVG(gastos_corrientes_pct)::numeric, 3)::float8 AS gastos_medios_pct,
               MIN(gastos_corrientes_pct)                AS gastos_min_pct,
               MAX(gastos_corrientes_pct)                AS gastos_max_pct
        FROM kid_actual
        GROUP BY gestora
        ORDER BY gestora
    """)
    por_sri = bd.ejecutar("SELECT sri, COUNT(*) AS clases FROM kid_actual GROUP BY sri ORDER BY sri")
    totales = bd.ejecutar("""
        SELECT COUNT(*) AS clases,
               COUNT(*) FILTER (WHERE revisar) AS para_revisar
        FROM kid_actual
    """)[0]
    return {"totales": totales, "por_gestora": por_gestora, "por_sri": por_sri}


@app.get("/documentos", summary="Documentos descargados por fuente")
def documentos(bd: BaseDatos = Depends(obtener_bd)):
    """Cuántos PDF tenemos de cada fuente y cuándo fue la última descarga (trazabilidad)."""
    return bd.ejecutar("""
        SELECT fuente, COUNT(*) AS documentos, MAX(fecha_descarga) AS ultima_descarga
        FROM documentos
        GROUP BY fuente
        ORDER BY fuente
    """)


# Punto de entrada para AWS Lambda: Lambda llama a `handler(evento, contexto)`.
# lifespan="off" porque no usamos eventos de arranque/parada de FastAPI.
handler = Mangum(app, lifespan="off")
