"""
crear_tablas.py — Crea (o actualiza) las tablas y la vista de base_datos/schema.sql.

Fase del pipeline: 4 (base de datos). Se ejecuta una vez tras desplegar la infraestructura
(el workflow de despliegue lo lanza solo), pero se puede repetir sin problema.

Uso:
    python -m base_datos.crear_tablas
"""

from pathlib import Path

from base_datos.db import BaseDatos
from dotenv import load_dotenv


def leer_sentencias(ruta: Path) -> list[str]:
    """
    Lee el fichero SQL y lo parte en sentencias sueltas.

    La Data API ejecuta UNA sentencia por llamada, así que:
      1) quitamos las líneas de comentario (las que empiezan por --),
      2) partimos por ";",
      3) descartamos los trozos vacíos.
    """
    lineas = [linea for linea in ruta.read_text(encoding="utf-8").splitlines()
              if not linea.strip().startswith("--")]
    texto = "\n".join(lineas)
    return [sentencia.strip() for sentencia in texto.split(";") if sentencia.strip()]


def main():
    # Lee el fichero .env (si existe) para poder ejecutar en local. En GitHub Actions no hay .env
    # y las variables vienen del propio workflow.
    load_dotenv()
    sentencias = leer_sentencias(Path(__file__).with_name("schema.sql"))
    bd = BaseDatos()
    for sentencia in sentencias:
        primera_linea = sentencia.splitlines()[0]
        print(f"Ejecutando: {primera_linea} ...")
        bd.ejecutar(sentencia)
    tablas = bd.ejecutar("SELECT table_name FROM information_schema.tables "
                         "WHERE table_schema = 'public' ORDER BY table_name")
    print("Tablas y vistas en la base de datos:", [t["table_name"] for t in tablas])


if __name__ == "__main__":
    main()
