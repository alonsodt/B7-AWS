# api/ — Fase 5: API HTTP

**Qué hace:** expone los datos de PostgreSQL a través de URLs, para que la app (o cualquiera) los consulte sin
conectarse a la base de datos. Es de **solo lectura**.

**Cómo está montada:** FastAPI dentro de una **AWS Lambda** con **Function URL**. Mangum traduce el evento de Lambda
al formato que entiende FastAPI. La Lambda solo tiene permiso para lanzar SQL en nuestro clúster (Data API) y leer
el secreto de su contraseña.

## Endpoints

| Método | Ruta | Devuelve |
|---|---|---|
| GET | `/` | Bienvenida y lista de rutas |
| GET | `/health` | `{"ok": true}` (no toca la BD) |
| GET | `/fondos?gestora=cobas&sri=4&solo_revisados=false` | Última versión de cada clase (vista `kid_actual`) |
| GET | `/fondos/{isin}` | Detalle de un ISIN (404 si no existe) |
| GET | `/estadisticas` | Por gestora (nº clases, SRI medio, gastos medios/mín/máx), por SRI y totales |
| GET | `/documentos` | Nº de PDF por fuente y fecha de la última descarga |
| GET | `/docs` | Documentación interactiva (la genera FastAPI sola) — ideal para la demo |

## Seguridad

- Los filtros viajan como **parámetros** de la Data API (`:gestora`), nunca pegados al SQL → sin inyección SQL
  (hay un test que lo comprueba).
- `sri` se valida (1-7) antes de llegar a la BD: un valor fuera de rango devuelve 422.

## Ficheros

| Fichero | Qué es |
|---|---|
| `main.py` | La API |
| `requirements.txt` | FastAPI + Mangum (boto3 ya viene en Lambda) |

El zip para Lambda (código + librerías para Linux) lo construye el workflow `desplegar.yml`.
