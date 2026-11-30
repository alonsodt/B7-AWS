"""
db.py — Ejecutar SQL en Aurora PostgreSQL a través de la RDS Data API.

Fase del pipeline: 4 (base de datos). Lo usan base_datos/cargar.py y la API (api/main.py).

¿Qué es la RDS Data API y por qué la usamos?
--------------------------------------------
Normalmente, para hablar con PostgreSQL hay que abrir una conexión de red al servidor
(puerto 5432), lo que obliga a meter la base de datos y la Lambda en la misma red privada
(VPC), gestionar usuarios y contraseñas, etc.
Con la Data API mandamos el SQL por HTTPS a un servicio de AWS, igual que subimos un fichero
a S3. AWS comprueba nuestros permisos (IAM) y saca la contraseña de Secrets Manager por
nosotros. Ventajas: la base de datos no necesita ser accesible desde Internet y en el
código no aparece ninguna contraseña.

Se configura con tres variables de entorno:
    DB_CLUSTER_ARN  -> el identificador (ARN) del clúster de Aurora
    DB_SECRET_ARN   -> el ARN del secreto con usuario y contraseña (lo crea Aurora sola)
    DB_NAME         -> el nombre de la base de datos (por defecto "kid")
"""

import json
import os
import time

import boto3
from botocore.exceptions import ClientError


def a_parametros(valores: dict) -> list[dict]:
    """
    Convierte un diccionario de Python en la lista de parámetros que espera la Data API.

    En el SQL escribimos :nombre y aquí damos su valor. NUNCA metemos los valores pegados
    en el texto del SQL (f"... WHERE isin = '{isin}'"): eso permitiría "inyección SQL", es decir,
    que alguien cuele órdenes SQL dentro de un dato. Con parámetros, la base de datos trata
    el valor siempre como dato, nunca como código.

    La Data API necesita saber el tipo de cada valor:
        None  -> {"isNull": True}
        bool  -> booleanValue   (ojo: se comprueba antes que int, porque en Python True es un int)
        int   -> longValue
        float -> doubleValue
        str   -> stringValue
    Fechas: se pasan como texto y se convierten en el SQL con CAST(:x AS DATE).
    """
    parametros = []
    for nombre, valor in valores.items():
        if valor is None:
            dato = {"isNull": True}
        elif isinstance(valor, bool):
            dato = {"booleanValue": valor}
        elif isinstance(valor, int):
            dato = {"longValue": valor}
        elif isinstance(valor, float):
            dato = {"doubleValue": valor}
        else:
            dato = {"stringValue": str(valor)}
        parametros.append({"name": nombre, "value": dato})
    return parametros


class BaseDatos:
    """Pequeña envoltura alrededor del cliente "rds-data" de boto3."""

    def __init__(self, cluster_arn: str = None, secret_arn: str = None, nombre: str = None, cliente=None):
        self.cluster_arn = cluster_arn or os.environ["DB_CLUSTER_ARN"]
        self.secret_arn = secret_arn or os.environ["DB_SECRET_ARN"]
        self.nombre = nombre or os.environ.get("DB_NAME", "kid")
        # `cliente` se puede pasar desde fuera en los tests para no llamar a AWS de verdad
        self.cliente = cliente or boto3.client("rds-data")

    def ejecutar(self, sql: str, valores: dict = None, intentos: int = 8) -> list[dict]:
        """
        Ejecuta UNA sentencia SQL y devuelve las filas (si las hay) como lista de diccionarios.

        Reintentos: nuestra base de datos se "duerme" (auto-pause) cuando no se usa, para no
        pagar. La primera consulta tras dormirse recibe el error DatabaseResumingException
        mientras se despierta (unos 15-30 segundos). En ese caso esperamos y repetimos.
        """
        argumentos = {
            "resourceArn": self.cluster_arn,
            "secretArn": self.secret_arn,
            "database": self.nombre,
            "sql": sql,
            "formatRecordsAs": "JSON",   # pide las filas como JSON: [{"isin": "...", "sri": 4}, ...]
        }
        if valores:
            argumentos["parameters"] = a_parametros(valores)

        for intento in range(1, intentos + 1):
            try:
                respuesta = self.cliente.execute_statement(**argumentos)
                break
            except ClientError as error:
                codigo = error.response["Error"]["Code"]
                if codigo in ("DatabaseResumingException", "DatabaseUnavailableException") and intento < intentos:
                    print(f"  La base de datos se está despertando... (intento {intento}/{intentos}, espero 10 s)")
                    time.sleep(10)
                    continue
                raise

        # Las sentencias que no devuelven filas (CREATE, INSERT sin RETURNING) no traen formattedRecords
        if "formattedRecords" in respuesta:
            return json.loads(respuesta["formattedRecords"])
        return []
