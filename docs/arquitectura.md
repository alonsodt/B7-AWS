# Arquitectura

> Versión actual: **la de referencia de los talleres** (implementada el 30/11/2026). Si cambiamos alguna pieza, actualizar este
> diagrama y justificarlo en [decisiones.md](decisiones.md).

```mermaid
flowchart LR
    subgraph Webs["Webs públicas de gestoras"]
        B[Bestinver]
        A[Azvalor]
        C[Cobas AM]
    end

    subgraph AWS
        S3[("S3 (privado)<br/>PDFs + manifiesto")]
        BR["Amazon Bedrock<br/>LLM con salida estructurada"]
        DB[("Aurora PostgreSQL<br/>Serverless v2<br/>(RDS Data API)")]
        API["Lambda + FastAPI<br/>(Function URL)"]
        APP["Streamlit<br/>(ECS Express Mode)"]
    end

    U((Usuario))
    GH["GitHub Actions<br/>Terraform (OIDC)"]

    B & A & C -->|"1. scraper<br/>(requests + BS4)"| S3
    S3 -->|"2. script por lotes"| BR
    BR -->|"3. JSON validado<br/>(esquema Anexo A)"| DB
    DB --> API
    API --> APP
    U --> APP
    U -.->|consultas directas| API
    GH -.->|"crea / actualiza<br/>toda la infraestructura"| AWS
```

## Recorrido de un KID, paso a paso

1. **Captura.** El scraper entra en la ficha del fondo, encuentra el enlace al PDF, lo descarga,
   calcula su huella SHA-256 y lo sube a S3. Apunta una línea en el manifiesto (fuente, URLs, fecha).
2. **Extracción.** `extraccion/extraer.py` recorre los PDF de `kid/` en S3 y se los pasa a Bedrock (Converse API)
   con el esquema de [`esquema_kid.py`](../extraccion/esquema_kid.py) en `outputConfig`. El modelo devuelve los campos
   respetando el esquema. Validamos en Python (rangos, ISIN web vs. PDF) y guardamos el resultado en
   `extracciones/<modelo>/<sha256>.json`. `evaluar.py` mide la precisión frente a una revisión manual.
3. **Carga.** `base_datos/cargar.py` inserta en PostgreSQL con «upsert» (si el PDF ya estaba, se actualiza en lugar
   de duplicarse). La vista `kid_actual` deja solo la versión más reciente de cada ISIN.
4. **Servicio.** La API (FastAPI en Lambda) consulta la base de datos y devuelve JSON.
5. **Visualización.** La app Streamlit llama a la API y pinta tablas y gráficos.
6. **Despliegue.** Toda la infraestructura la crea Terraform desde GitHub Actions (`desplegar.yml`), que entra en AWS
   por OIDC (sin claves guardadas). Los pasos 1-3 se lanzan con el workflow `pipeline.yml`.

## Qué es público y qué no

| Pieza | ¿Accesible desde Internet? |
|---|---|
| Bucket S3 | ❌ No (bloqueo de acceso público) |
| Base de datos | ❌ No (solo vía Data API con permisos IAM) |
| API (Function URL) | ✅ Sí — es una de las dos puertas permitidas |
| App Streamlit | ✅ Sí — es la otra puerta permitida |
