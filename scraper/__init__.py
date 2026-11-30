"""
Paquete `scraper` — Fases 1 y 2 del pipeline: captura de los KID y almacenamiento.

Módulos:
    robots.py    -> ¿nos deja la web descargar esta URL? (lee y aplica robots.txt)
    red.py       -> descargas "educadas": User-Agent, pausas y reintentos
    fuentes.py   -> una función por gestora que encuentra los enlaces a los KID
    almacen.py   -> guarda los PDF (en local o en S3) y escribe el manifiesto
    capturar.py  -> el script principal que lo une todo

Uso (desde la raíz del repositorio):
    python -m scraper.capturar --destino local
    python -m scraper.capturar --destino s3
"""
