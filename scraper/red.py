"""
red.py — Descargas "educadas" desde Internet.

Fase del pipeline: 1 (captura).

Todas las peticiones HTTP del scraper pasan por aquí, así las normas de buena conducta
están en un único sitio:
  * Nos identificamos con un User-Agent propio del proyecto (genérico, sin datos personales).
  * Esperamos unos segundos entre peticiones para no saturar las webs de las gestoras.
  * Si una petición falla por un problema temporal, reintentamos un par de veces.
"""

import time

import requests

# Cómo nos presentamos ante las webs. Así, si su administrador ve nuestras visitas en
# sus registros, sabe qué son. (Sin emails ni nombres: el repositorio es público.)
USER_AGENT = "Mozilla/5.0 (compatible; practica-master-kid/1.0; proyecto educativo)"

# Segundos de espera entre una petición y la siguiente.
PAUSA_SEGUNDOS = 2


class Navegador:
    """
    Pequeño "navegador" que recuerda cuándo hizo la última petición para respetar la pausa.

    Usamos una `requests.Session` porque reutiliza la conexión con el servidor
    (más rápido y menos carga para la web).
    """

    def __init__(self, pausa: float = PAUSA_SEGUNDOS):
        self.sesion = requests.Session()
        self.sesion.headers["User-Agent"] = USER_AGENT
        self.pausa = pausa
        self.ultima_peticion = 0.0
        self.peticiones_hechas = 0

    def _esperar_turno(self):
        """Duerme lo necesario para que entre dos peticiones pasen al menos `pausa` segundos."""
        transcurrido = time.time() - self.ultima_peticion
        if transcurrido < self.pausa:
            time.sleep(self.pausa - transcurrido)
        self.ultima_peticion = time.time()

    def obtener(self, url: str, intentos: int = 3) -> requests.Response:
        """
        Descarga una URL y devuelve la respuesta. Lanza un error si tras `intentos` sigue fallando.

        Reintentamos solo los errores "temporales" (red caída, servidor saturado 5xx). Un 404
        (no existe) no se arregla reintentando, así que lo devolvemos tal cual.
        """
        for intento in range(1, intentos + 1):
            self._esperar_turno()
            self.peticiones_hechas += 1
            try:
                respuesta = self.sesion.get(url, timeout=60)
                if respuesta.status_code < 500:
                    return respuesta
                motivo = f"el servidor respondió {respuesta.status_code}"
            except requests.RequestException as error:
                motivo = str(error)
            print(f"    Intento {intento}/{intentos} fallido para {url}: {motivo}")
            time.sleep(5 * intento)  # cada reintento espera un poco más ("backoff")
        raise RuntimeError(f"No se pudo descargar {url} tras {intentos} intentos")
