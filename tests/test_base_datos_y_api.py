"""
Tests de la base de datos (parámetros, lectura del schema.sql) y de la API con una base de datos FALSA.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app, obtener_bd
from base_datos.crear_tablas import leer_sentencias
from base_datos.db import a_parametros


def test_parametros_data_api():
    parametros = {p["name"]: p["value"] for p in a_parametros(
        {"texto": "ES01", "entero": 4, "decimal": 1.25, "nulo": None, "booleano": True})}
    assert parametros["texto"] == {"stringValue": "ES01"}
    assert parametros["entero"] == {"longValue": 4}
    assert parametros["decimal"] == {"doubleValue": 1.25}
    assert parametros["nulo"] == {"isNull": True}
    assert parametros["booleano"] == {"booleanValue": True}   # y no longValue, aunque True sea un int


def test_schema_sql_tiene_las_sentencias_esperadas():
    sentencias = leer_sentencias(Path("base_datos/schema.sql"))
    assert len(sentencias) == 4          # 2 tablas + 1 índice + 1 vista
    assert sentencias[0].startswith("CREATE TABLE IF NOT EXISTS documentos")


FONDO = {"isin": "ES0119184036", "nombre_producto": "Cobas Iberia FI", "nombre_clase": "Clase A",
         "gestora": "Cobas Asset Management SGIIC SA", "sri": 4, "gastos_corrientes_pct": 1.5}


class BaseDatosFalsa:
    """Devuelve datos fijos y guarda el último SQL recibido para poder comprobarlo."""

    def __init__(self):
        self.ultimo_sql, self.ultimos_valores = None, None

    def ejecutar(self, sql, valores=None):
        self.ultimo_sql, self.ultimos_valores = sql, valores
        if "WHERE isin = :isin" in sql:
            return [FONDO] if valores["isin"] == FONDO["isin"] else []
        return [FONDO]


bd_falsa = BaseDatosFalsa()
app.dependency_overrides[obtener_bd] = lambda: bd_falsa   # la API usará la BD falsa
cliente = TestClient(app)


def test_health():
    assert cliente.get("/health").json() == {"ok": True}


def test_listar_fondos_con_filtros_parametrizados():
    respuesta = cliente.get("/fondos", params={"gestora": "cobas", "sri": 4})
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 1
    # El valor del filtro viaja como PARÁMETRO, no pegado en el SQL (protección contra inyección SQL)
    assert "cobas" not in bd_falsa.ultimo_sql
    assert bd_falsa.ultimos_valores == {"gestora": "%cobas%", "sri": 4}


def test_sri_fuera_de_rango_da_error_422():
    assert cliente.get("/fondos", params={"sri": 9}).status_code == 422


def test_detalle_y_404():
    assert cliente.get("/fondos/es0119184036").json()["isin"] == "ES0119184036"   # en minúsculas también vale
    assert cliente.get("/fondos/ES0000000000").status_code == 404
