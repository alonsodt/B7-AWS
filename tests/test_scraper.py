"""
Tests del scraper: robots.txt, recetas de las gestoras y metadatos de S3.

Un "test" es una función que comprueba que el código hace lo que esperamos. Se ejecutan con:
    python -m pytest
Si alguna comprobación (assert) falla, pytest lo dice. Así, si alguien cambia el código y
rompe algo, nos enteramos antes de desplegar. Estos tests NO usan Internet ni AWS.
"""

from scraper.almacen import a_metadatos_s3, calcular_sha256, desde_metadatos_s3
from scraper.fuentes import buscar_kids_cobas
from scraper.robots import esta_permitida, interpretar_reglas

# Copia (resumida) del robots.txt real de Bestinver
ROBOTS_BESTINVER = """
User-agent: Googlebot
User-agent: *
Disallow: /wp-admin/
Allow: /wp-admin/admin-ajax.php
Disallow: /*.pdf$
Allow: /*.css$

User-agent: libwww
Disallow: /
"""


def test_lee_solo_las_reglas_de_todos_los_robots():
    reglas = interpretar_reglas(ROBOTS_BESTINVER)
    # El "Disallow: /" de libwww no nos aplica (no somos libwww)
    assert ("disallow", "/") not in reglas
    assert ("disallow", "/*.pdf$") in reglas


def test_pdf_que_termina_en_pdf_bloqueado():
    reglas = interpretar_reglas(ROBOTS_BESTINVER)
    # "/*.pdf$": cualquier ruta que TERMINE en .pdf está prohibida
    url = "https://www.bestinver.es/wp-content/uploads/x_datos_fundamentales.pdf"
    assert esta_permitida(url, reglas) is False


def test_pdf_con_parametros_permitido_como_dice_el_estandar():
    reglas = interpretar_reglas(ROBOTS_BESTINVER)
    # Con "?h=0.19" la URL ya no termina en .pdf, así que "/*.pdf$" no aplica (D-006)
    url = "https://www.bestinver.es/wp-content/uploads/x_datos_fundamentales.pdf?h=0.19"
    assert esta_permitida(url, reglas) is True


def test_paginas_html_permitidas():
    reglas = interpretar_reglas(ROBOTS_BESTINVER)
    assert esta_permitida("https://www.bestinver.es/fondos-de-inversion/bestinver-bolsa/", reglas) is True


def test_gana_la_regla_mas_especifica():
    reglas = interpretar_reglas(ROBOTS_BESTINVER)
    # /wp-admin/ está prohibido, pero /wp-admin/admin-ajax.php tiene un Allow más largo (más específico)
    assert esta_permitida("https://www.bestinver.es/wp-admin/admin-ajax.php", reglas) is True
    assert esta_permitida("https://www.bestinver.es/wp-admin/otra.php", reglas) is False


def test_sin_reglas_todo_permitido():
    assert esta_permitida("https://www.cobasam.com/cualquier.pdf", []) is True


class NavegadorFalso:
    """Sustituye al Navegador real: en vez de ir a Internet, devuelve HTML preparado."""

    def __init__(self, paginas: dict):
        self.paginas = paginas

    def obtener(self, url):
        class Respuesta:
            text = self.paginas[url]

            def raise_for_status(self):
                pass
        return Respuesta()


def test_receta_cobas_una_entrada_por_clase():
    listado = '<a href="https://www.cobasam.com/productos/inversion-libre/cobas_iberia/">Iberia</a>'
    ficha = """
    <article class="ficha"><p>Código ISIN</p><p>ES0119184036</p>
       <a href="https://s3/Cobas+Iberia/Clase+A/dfi-iberia.pdf">PRIIP pdf</a></article>
    <article class="ficha"><p>Código ISIN</p><p>ES0119184028</p>
       <a href="https://s3/Cobas+Iberia/Clase+B/dfi-iberia.pdf">PRIIP pdf</a></article>
    """
    navegador = NavegadorFalso({
        "https://www.cobasam.com/productos/": listado,
        "https://www.cobasam.com/productos/inversion-libre/cobas_iberia/": ficha,
    })
    kids = buscar_kids_cobas(navegador)
    assert [k["isin_web"] for k in kids] == ["ES0119184036", "ES0119184028"]
    assert [k["clase_web"] for k in kids] == ["Clase A", "Clase B"]


def test_metadatos_s3_ida_y_vuelta():
    registro = {"fuente": "cobas", "url_pdf": "https://x/Clase+A/dfi.pdf", "clase_web": "Clase Ñ",
                "isin_web": None, "url_ficha": "https://x/", "fecha_descarga": "2026-11-30T10:00:00+00:00"}
    metadatos = a_metadatos_s3(registro)
    assert all(valor.isascii() for valor in metadatos.values())   # S3 solo admite ASCII
    assert desde_metadatos_s3(metadatos)["clase_web"] == "Clase Ñ"
    assert desde_metadatos_s3(metadatos)["url_pdf"] == "https://x/Clase+A/dfi.pdf"


def test_misma_huella_para_el_mismo_contenido():
    assert calcular_sha256(b"%PDF-1.7 hola") == calcular_sha256(b"%PDF-1.7 hola")
    assert calcular_sha256(b"%PDF-1.7 hola") != calcular_sha256(b"%PDF-1.7 adios")
