"""
robots.py — Comprueba si el fichero robots.txt de una web nos permite descargar una URL.

Fase del pipeline: 1 (captura). Lo usa `capturar.py` antes de cada descarga.

¿Qué es robots.txt?
-------------------
Un fichero de texto que cada web publica en https://<dominio>/robots.txt para decir a los
programas automáticos ("robots") qué partes pueden visitar. No es una barrera técnica
(nadie nos impide descargar), es una norma de cortesía. Respetarla es parte del
"scraping responsable" que pide el enunciado.

Ejemplo real (Bestinver, noviembre 2026):

    User-agent: *
    Disallow: /*.pdf$

    -> "A todos los robots (*): no descarguéis nada cuya ruta termine en .pdf"
       El * significa "cualquier texto" y el $ significa "aquí termina la ruta".

¿Por qué no usamos `urllib.robotparser` de Python?
--------------------------------------------------
Porque NO entiende los comodines `*` y `$` (solo compara el principio de la ruta), así
que trataría "/*.pdf$" como un texto literal y no bloquearía nunca nada. Por eso
escribimos nuestro propio comprobador, pequeño y fácil de leer.

Cómo leemos la regla (ver docs/decisiones.md, D-006, revisada el 30/11)
-----------------------------------------------------------------------
Las URLs de los PDF de Bestinver llevan detrás un parámetro (`...datos_fundamentales.pdf?h=0.19`).
El estándar compara las reglas con la ruta + los parámetros, y el `$` significa «aquí termina
la URL». Como estas URLs terminan en "?h=0.19" y no en ".pdf", la regla `/*.pdf$` NO les aplica.
(La documentación de Google pone el mismo ejemplo: `/*.php$` no bloquea `/fichero.php?parametros`.)
Al principio fuimos más estrictos que el estándar (comparábamos sin parámetros); lo cambiamos
tras ver que el profesor descarga estos mismos PDF en el taller. Seguimos siendo responsables:
pausa entre peticiones, User-Agent identificado y nunca descargamos dos veces el mismo fichero.
"""

import re
from urllib.parse import urlparse

import requests

# Interruptor de cómo leemos las reglas (D-006):
#   False -> comparamos con la ruta + parámetros, como dice el estándar  <- LO QUE USAMOS
#            Con Bestinver: sus PDF se descargan, porque la URL termina en "?h=..." y no en ".pdf".
#   True  -> comparamos con la ruta SIN parámetros (más estricto que el estándar).
#            Con Bestinver: sus PDF quedarían bloqueados.
# Si el grupo decide cambiarlo, apuntadlo en docs/decisiones.md con el motivo.
COMPARAR_SIN_PARAMETROS = False


# ---------------------------------------------------------------------------
# 1) Leer el robots.txt y quedarnos con las reglas que nos aplican
# ---------------------------------------------------------------------------
def descargar_reglas(dominio: str, user_agent: str) -> list[tuple[str, str]]:
    """
    Descarga https://<dominio>/robots.txt y devuelve las reglas para todos los robots ("*").

    Parámetros
    ----------
    dominio : str
        Por ejemplo "https://www.bestinver.es".
    user_agent : str
        El User-Agent con el que pedimos el fichero.

    Devuelve
    --------
    list[tuple[str, str]]
        Lista de pares (tipo, patrón), p. ej. [("disallow", "/*.pdf$"), ("allow", "/*.css$")].
        Lista vacía si no hay robots.txt o no se puede leer (eso significa "todo permitido").
    """
    try:
        respuesta = requests.get(f"{dominio}/robots.txt", headers={"User-Agent": user_agent}, timeout=20)
    except requests.RequestException as error:
        print(f"  [robots] No se pudo leer el robots.txt de {dominio} ({error}). Se asume que no hay reglas.")
        return []

    # El estándar (RFC 9309) dice: si robots.txt no existe o da un error 4xx, se puede acceder a todo.
    # Azvalor, por ejemplo, responde 418 ("soy una tetera", un código de broma que usan algunos cortafuegos).
    if respuesta.status_code != 200:
        print(f"  [robots] {dominio}/robots.txt respondió {respuesta.status_code}: se asume que no hay reglas.")
        return []

    return interpretar_reglas(respuesta.text)


def interpretar_reglas(texto_robots: str) -> list[tuple[str, str]]:
    """
    Convierte el texto de un robots.txt en la lista de reglas que aplican a "User-agent: *".

    Un robots.txt se organiza en GRUPOS: una o varias líneas "User-agent" seguidas de sus
    reglas "Allow"/"Disallow". Nosotros no somos ningún robot conocido (Googlebot, etc.),
    así que nos aplican las reglas de los grupos que incluyen "User-agent: *".
    """
    reglas = []
    agentes_del_grupo = []      # user-agents del grupo que estamos leyendo
    leyendo_reglas = False      # True cuando ya han empezado las líneas Allow/Disallow del grupo

    for linea in texto_robots.splitlines():
        # Quitamos comentarios (lo que va tras #) y espacios sobrantes
        linea = linea.split("#", 1)[0].strip()
        if ":" not in linea:
            continue
        clave, valor = linea.split(":", 1)
        clave = clave.strip().lower()
        valor = valor.strip()

        if clave == "user-agent":
            # Si veníamos leyendo reglas, este User-agent abre un grupo NUEVO
            if leyendo_reglas:
                agentes_del_grupo = []
                leyendo_reglas = False
            agentes_del_grupo.append(valor)
        elif clave in ("allow", "disallow"):
            leyendo_reglas = True
            # Un "Disallow:" vacío significa "no prohíbo nada", así que lo ignoramos
            if "*" in agentes_del_grupo and valor:
                reglas.append((clave, valor))

    return reglas


# ---------------------------------------------------------------------------
# 2) Comprobar una URL contra las reglas
# ---------------------------------------------------------------------------
def patron_a_regex(patron: str) -> re.Pattern:
    """
    Traduce un patrón de robots.txt a una expresión regular de Python.

      "*"  -> ".*"  (cualquier texto)
      "$"  al final -> fin de la ruta
      el resto se compara literalmente (re.escape evita que "." signifique "cualquier carácter")
    """
    termina_en_dolar = patron.endswith("$")
    if termina_en_dolar:
        patron = patron[:-1]
    regex = ".*".join(re.escape(trozo) for trozo in patron.split("*"))
    return re.compile("^" + regex + ("$" if termina_en_dolar else ""))


def esta_permitida(url: str, reglas: list[tuple[str, str]]) -> bool:
    """
    Devuelve True si las reglas permiten descargar la URL.

    Criterio del estándar: gana la regla MÁS ESPECÍFICA (la de patrón más largo) que encaje.
    Si empatan un Allow y un Disallow, gana Allow. Si ninguna encaja, está permitida.
    """
    # Por defecto comparamos ruta + parámetros, como el estándar (ver docstring del módulo y D-006)
    partes = urlparse(url)
    ruta = partes.path or "/"
    if not COMPARAR_SIN_PARAMETROS and partes.query:
        ruta += "?" + partes.query

    mejor_longitud = -1
    permitido = True
    for tipo, patron in reglas:
        if patron_a_regex(patron).match(ruta):
            longitud = len(patron)
            if longitud > mejor_longitud or (longitud == mejor_longitud and tipo == "allow"):
                mejor_longitud = longitud
                permitido = tipo == "allow"
    return permitido


class ComprobadorRobots:
    """
    Guarda las reglas de cada dominio para no descargar su robots.txt una y otra vez.

    Uso:
        robots = ComprobadorRobots(user_agent)
        if robots.puede_descargar(url): ...
    """

    def __init__(self, user_agent: str):
        self.user_agent = user_agent
        self.reglas_por_dominio = {}   # caché: {"https://www.bestinver.es": [reglas...]}

    def puede_descargar(self, url: str) -> bool:
        partes = urlparse(url)
        dominio = f"{partes.scheme}://{partes.netloc}"
        if dominio not in self.reglas_por_dominio:
            self.reglas_por_dominio[dominio] = descargar_reglas(dominio, self.user_agent)
        return esta_permitida(url, self.reglas_por_dominio[dominio])
