"""
Tests de la extracción: el esquema cumple las reglas de Bedrock y la llamada usa salida estructurada.
Usan un cliente de Bedrock FALSO, así que no cuestan dinero ni necesitan AWS.
"""

import json

from extraccion.esquema_kid import ESQUEMA_KID, validar_kid
from extraccion.extraer import comprobar_contra_web, extraer_de_pdf

EJEMPLO = {
    "isin": "ES0000000001", "nombre_producto": "Fondo Ejemplo FI", "nombre_clase": None,
    "gestora": "Gestora Ejemplo SGIIC", "fecha_documento": "2026-01-01", "sri": 4,
    "periodo_mantenimiento_anios": 5, "gastos_corrientes_pct": 1.25,
    "costes_entrada_pct": 0, "costes_salida_pct": 0,
}


def test_esquema_compatible_con_bedrock():
    """Bedrock exige additionalProperties=false y NO admite minimum/maximum/minLength/maxLength."""
    assert ESQUEMA_KID["additionalProperties"] is False
    assert set(ESQUEMA_KID["required"]) == set(ESQUEMA_KID["properties"])
    for nombre, propiedad in ESQUEMA_KID["properties"].items():
        for prohibida in ("minimum", "maximum", "minLength", "maxLength", "multipleOf"):
            assert prohibida not in propiedad, f"'{prohibida}' en '{nombre}' haría fallar a Bedrock"


def test_ejemplo_correcto_sin_avisos():
    assert validar_kid(EJEMPLO) == []


def test_detecta_sri_fuera_de_rango_y_campos_vacios():
    avisos = validar_kid({**EJEMPLO, "sri": 9, "isin": None})
    assert any("SRI" in a for a in avisos)
    assert any("'isin'" in a for a in avisos)


def test_detecta_isin_distinto_al_de_la_web():
    assert comprobar_contra_web(EJEMPLO, {"isin_web": "ES9999999999"})
    assert comprobar_contra_web(EJEMPLO, {"isin_web": "ES0000000001"}) == []


class BedrockFalso:
    """Imita a boto3.client('bedrock-runtime'): guarda lo que le pedimos y devuelve una respuesta fija."""

    def __init__(self):
        self.peticion = None

    def converse(self, **kwargs):
        self.peticion = kwargs
        return {
            "output": {"message": {"role": "assistant", "content": [{"text": json.dumps(EJEMPLO)}]}},
            "stopReason": "end_turn",
            "usage": {"inputTokens": 3000, "outputTokens": 120},
        }


def test_evaluacion_compara_con_tolerancia_y_normalizando():
    from extraccion.evaluar import es_correcto, evaluar
    assert es_correcto("gestora", "Cobas Asset Management, S.G.I.I.C., S.A.", "Cobas Asset Management SGIIC SA")
    assert es_correcto("nombre_producto", "Cobas Selección, FI", "Cobas Seleccion FI")
    assert es_correcto("gastos_corrientes_pct", "1.9", 1.90)
    assert not es_correcto("gastos_corrientes_pct", "1.11", 0.13)
    assert es_correcto("nombre_clase", "", None)          # vacío en la tabla = el modelo debe decir null
    assert not es_correcto("nombre_clase", "", "Clase A")  # inventarse una clase es un error

    verdad = [{"isin": "ES0000000001", "sri": "4", "gastos_corrientes_pct": "1.25", "nombre_clase": ""}]
    resultado = evaluar(verdad, {"ES0000000001": EJEMPLO})
    assert resultado["por_campo"]["sri"] == [1, 1]
    assert resultado["por_campo"]["gastos_corrientes_pct"] == [1, 1]


def test_la_llamada_usa_salida_estructurada():
    cliente = BedrockFalso()
    resultado = extraer_de_pdf(cliente, "modelo-de-prueba", b"%PDF-falso")

    formato = cliente.peticion["outputConfig"]["textFormat"]
    assert formato["type"] == "json_schema"
    # El esquema que viaja a Bedrock es exactamente el nuestro
    assert json.loads(formato["structure"]["jsonSchema"]["schema"]) == ESQUEMA_KID
    # El PDF va como documento, no como texto pegado
    assert cliente.peticion["messages"][0]["content"][0]["document"]["format"] == "pdf"
    assert resultado["datos"]["sri"] == 4
    assert resultado["tokens_entrada"] == 3000
