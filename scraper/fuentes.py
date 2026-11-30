"""
fuentes.py — Una función por gestora que encuentra los enlaces a sus KID.

Fase del pipeline: 1 (captura).

Cada web está hecha de una forma distinta, así que cada gestora necesita su propia
"receta" para encontrar los PDF. Todas las funciones devuelven lo mismo: una lista de
diccionarios (uno por KID encontrado) con esta forma:

    {
        "fuente":    "cobas",                       # de qué gestora viene
        "url_ficha": "https://.../cobas_internacional/",  # página donde estaba el enlace
        "url_pdf":   "https://.../dfi-internacional.pdf", # el PDF del KID
        "isin_web":  "ES0119199000" o None,         # ISIN que muestra la web (para comprobar luego)
        "clase_web": "Clase A" o None,              # clase que indica la web, si la hay
    }

Cómo se descubrieron estas recetas (inspección manual con F12, noviembre de 2026):
  * Bestinver: listado en /fondos-de-inversion/ -> ficha de cada fondo -> enlace "Datos Fundamentales".
  * Azvalor:   listado en /fondos/ -> ficha -> enlace "Folleto simplificado (DFP)". El nombre del PDF
               lleva la fecha (DFP-Internacional-09.01.2026.pdf), por eso hay que leerlo del HTML.
  * Cobas:     listado en /productos/ -> ficha con un bloque <article class="ficha"> por clase (A, B, C, D),
               cada uno con su ISIN y su enlace "PRIIP pdf".

⚠️ Si una web cambia su diseño, estas recetas dejarán de encontrar enlaces. El script
principal avisa cuando una gestora devuelve 0 KID, para que nos demos cuenta.
"""

import re
from urllib.parse import unquote_plus, urljoin

from bs4 import BeautifulSoup

# Expresión regular de un ISIN: 2 letras de país + 9 caracteres alfanuméricos + 1 dígito.
PATRON_ISIN = re.compile(r"\b[A-Z]{2}[A-Z0-9]{9}[0-9]\b")


def _leer_html(navegador, url: str) -> BeautifulSoup:
    """Descarga una página y la convierte en un objeto BeautifulSoup para poder buscar en ella."""
    respuesta = navegador.obtener(url)
    respuesta.raise_for_status()  # si es un 404 u otro error, paramos con un mensaje claro
    return BeautifulSoup(respuesta.text, "html.parser")


def _texto(elemento) -> str:
    """Texto visible de un elemento HTML, con los espacios normalizados."""
    return " ".join(elemento.get_text(" ", strip=True).split())


def _enlaces_de_fichas(navegador, url_listado: str, patron_ruta: str) -> list[str]:
    """
    Busca en una página de listado los enlaces a las fichas de los fondos.

    Parámetros
    ----------
    url_listado : str
        Página que lista todos los fondos.
    patron_ruta : str
        Expresión regular que deben cumplir las rutas de las fichas.

    Devuelve
    --------
    list[str]
        URLs absolutas y sin repetir, en orden alfabético.
    """
    html = _leer_html(navegador, url_listado)
    fichas = set()
    for enlace in html.find_all("a", href=True):
        url = urljoin(url_listado, enlace["href"])   # convierte "/fondos/x/" en "https://web/fondos/x/"
        url = url.split("#")[0].split("?")[0]        # quitamos anclas y parámetros
        if re.search(patron_ruta, url):
            fichas.add(url)
    return sorted(fichas)


# ---------------------------------------------------------------------------
# 1) Bestinver (dificultad baja)
# ---------------------------------------------------------------------------
# Páginas que están dentro de /fondos-de-inversion/ pero NO son fichas de un fondo.
BESTINVER_NO_SON_FONDOS = {
    "como-contratar-un-fondo-de-inversion",
    "como-funcionan-y-que-ventajas-tienen",
    "por-que-un-fondo-de-inversion",
    "otros",
    "sicav-luxemburguesas",
}


def buscar_kids_bestinver(navegador) -> list[dict]:
    """Encuentra los KID de Bestinver: una clase por ficha, enlace con el texto "Datos Fundamentales"."""
    url_listado = "https://www.bestinver.es/fondos-de-inversion/"
    fichas = _enlaces_de_fichas(navegador, url_listado, r"bestinver\.es/fondos-de-inversion/[a-z0-9-]+/$")
    fichas = [f for f in fichas if f.rstrip("/").rsplit("/", 1)[-1] not in BESTINVER_NO_SON_FONDOS]

    kids = []
    for url_ficha in fichas:
        html = _leer_html(navegador, url_ficha)
        # Buscamos por el TEXTO visible del enlace. Ojo: no vale html.find("a", string=...), porque
        # el texto está dentro de otra etiqueta (<a><span>Datos Fundamentales</span></a>) y
        # `string=` solo funciona cuando el texto es hijo directo del <a>.
        enlace = None
        for candidato in html.find_all("a", href=True):
            if re.search(r"datos\s+fundamentales", _texto(candidato), re.I):
                enlace = candidato
                break
        if enlace is None:
            print(f"    (sin enlace 'Datos Fundamentales' en {url_ficha})")
            continue
        isines = PATRON_ISIN.findall(html.get_text(" "))
        kids.append({
            "fuente": "bestinver",
            "url_ficha": url_ficha,
            "url_pdf": urljoin(url_ficha, enlace["href"]),
            "isin_web": isines[0] if isines else None,
            "clase_web": None,
        })
    return kids


# ---------------------------------------------------------------------------
# 2) Azvalor (dificultad media)
# ---------------------------------------------------------------------------
def buscar_kids_azvalor(navegador) -> list[dict]:
    """Encuentra los KID de Azvalor: enlace "Folleto simplificado (DFP)" en la ficha de cada fondo."""
    url_listado = "https://www.azvalor.com/fondos/"
    fichas = _enlaces_de_fichas(navegador, url_listado, r"azvalor\.com/fondos-de-inversion/[a-z0-9-]+/$")

    kids = []
    for url_ficha in fichas:
        html = _leer_html(navegador, url_ficha)
        # Buscamos el enlace por su TEXTO, no por la URL, porque la URL cambia con cada versión (lleva la fecha).
        enlace = None
        for candidato in html.find_all("a", href=True):
            if re.search(r"folleto simplificado|\bDFP\b", _texto(candidato), re.I):
                enlace = candidato
                break
        if enlace is None:
            print(f"    (sin enlace 'Folleto simplificado (DFP)' en {url_ficha})")
            continue
        isines = PATRON_ISIN.findall(html.get_text(" "))
        kids.append({
            "fuente": "azvalor",
            "url_ficha": url_ficha,
            "url_pdf": urljoin(url_ficha, enlace["href"]),
            "isin_web": isines[0] if isines else None,
            "clase_web": None,
        })
    return kids


# ---------------------------------------------------------------------------
# 3) Cobas AM (dificultad media-alta: varias clases por ficha)
# ---------------------------------------------------------------------------
def buscar_kids_cobas(navegador) -> list[dict]:
    """
    Encuentra los KID de Cobas. Cada ficha tiene un bloque <article class="ficha"> por clase,
    con su ISIN ("Código ISIN") y su enlace "PRIIP pdf". Solo miramos fondos de inversión
    (ruta /productos/inversion-libre/...), no planes de pensiones, que no publican KID PRIIP.
    """
    url_listado = "https://www.cobasam.com/productos/"
    fichas = _enlaces_de_fichas(navegador, url_listado, r"cobasam\.com/productos/inversion-libre/[^/]+/$")

    kids = []
    for url_ficha in fichas:
        html = _leer_html(navegador, url_ficha)
        encontrados_en_ficha = 0
        for bloque in html.find_all("article", class_="ficha"):
            # El enlace al KID: su URL contiene "/dfi-" o su texto dice "PRIIP"
            enlace = None
            for candidato in bloque.find_all("a", href=True):
                if "/dfi-" in candidato["href"] or "priip" in _texto(candidato).lower():
                    enlace = candidato
                    break
            if enlace is None:
                continue

            isines = PATRON_ISIN.findall(bloque.get_text(" "))
            url_pdf = urljoin(url_ficha, enlace["href"])
            # La clase viene en la propia URL: ".../Cobas+Internacional/Clase+A/dfi-internacional.pdf"
            clase = re.search(r"/(Clase[^/]*)/", unquote_plus(url_pdf))
            kids.append({
                "fuente": "cobas",
                "url_ficha": url_ficha,
                "url_pdf": url_pdf,
                "isin_web": isines[0] if isines else None,
                "clase_web": clase.group(1) if clase else None,
            })
            encontrados_en_ficha += 1
        if encontrados_en_ficha == 0:
            print(f"    (sin bloques con 'PRIIP pdf' en {url_ficha})")
    return kids


# Diccionario que relaciona el nombre de cada fuente con su función.
# Así el script principal puede recorrerlas todas sin un if por gestora.
FUENTES = {
    "bestinver": buscar_kids_bestinver,
    "azvalor": buscar_kids_azvalor,
    "cobas": buscar_kids_cobas,
}
