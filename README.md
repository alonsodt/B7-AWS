# Pipeline de datos de fondos: del KID al dashboard en AWS

Práctica B7 · Módulo Cloud · Máster

Descargamos automáticamente los **KID** (Documentos de Datos Fundamentales) que publican las gestoras de fondos,
extraemos sus datos clave (ISIN, riesgo, costes…) con un modelo de IA de **Amazon Bedrock** usando
**salidas estructuradas**, los guardamos en **PostgreSQL** y los ofrecemos mediante una **API** y un **dashboard**.
Toda la infraestructura se define con **Terraform** y se despliega desde **GitHub Actions**.

## Integrantes

- Alonso Díaz
- Piettro Rodrigues
- Raúl Rodríguez

## URLs

| Servicio | URL |
|---|---|
| Aplicación web | https://ki-1cf97da32090464c8dec6e61fd9b449b.ecs.eu-west-1.on.aws |
| API | https://qfvdkierfhbety3ol4raj27qoa0kbtef.lambda-url.eu-west-1.on.aws/ · documentación interactiva en [`/docs`](https://qfvdkierfhbety3ol4raj27qoa0kbtef.lambda-url.eu-west-1.on.aws/docs) |

_Desplegadas el 30/11/2026. Si se vuelve a desplegar tras un `destruir`, las URLs cambian: copiarlas del Summary
del workflow `desplegar`. La base de datos se pausa sola: la primera visita puede tardar ~30 s._

## Arquitectura

```mermaid
flowchart LR
    W["Webs de gestoras<br/>Azvalor · Cobas · Bestinver"] -->|"1 scraper (respeta robots.txt)"| S3[("S3 privado<br/>PDF + metadatos")]
    S3 -->|"2 PDF"| BR["Amazon Bedrock<br/>Converse + salida estructurada"]
    BR -->|"3 JSON validado"| S3E[("S3<br/>extracciones/")]
    S3E -->|"4 upsert por SHA-256"| DB[("Aurora PostgreSQL<br/>Serverless v2")]
    DB -->|Data API| API["Lambda + FastAPI<br/>Function URL"]
    API --> APP["Streamlit<br/>ECS Express Mode"]
    GH["GitHub Actions<br/>OIDC, sin claves"] -.->|"Terraform"| S3 & DB & API & APP
    GH -.->|"workflow pipeline"| W
```

| Capa | Tecnología | Código |
|---|---|---|
| Captura | Python + requests + BeautifulSoup, comprobador propio de `robots.txt` | [`scraper/`](scraper/) |
| Almacenamiento | S3 privado: `kid/<fuente>/<sha256>.pdf` + metadatos + manifiestos JSONL | [`scraper/almacen.py`](scraper/almacen.py) |
| Extracción | Bedrock Converse API con `outputConfig` (esquema JSON), Kimi K3.1 (D-014) | [`extraccion/`](extraccion/) |
| Base de datos | Aurora PostgreSQL Serverless v2 (0-2 ACU, auto-pausa) + RDS Data API | [`base_datos/`](base_datos/) |
| API | FastAPI en Lambda (Mangum) con Function URL, solo lectura | [`api/`](api/) |
| Visualización | Streamlit en ECS Express Mode, con interpretación de cada gráfico | [`app/`](app/) |
| Despliegue | Terraform + GitHub Actions (OIDC, estado en S3) | [`infra/`](infra/), [`.github/workflows/`](.github/workflows/) |

Recorrido detallado de un KID en [docs/arquitectura.md](docs/arquitectura.md).

## Decisiones principales

Todas, con su porqué y la alternativa descartada, en [docs/decisiones.md](docs/decisiones.md). Resumen:

1. **Seguimos la arquitectura de referencia** del taller (D-001): el objetivo es aprender cada pieza.
2. **Scraping responsable**: `robots.txt` leído como el estándar (con comodines `*` y `$`), 2 s de pausa y sin
   repetir descargas (D-006). Azvalor (5), Cobas (22) y Bestinver (22): **49 KID de 3 fuentes**.
3. **Sin duplicados por diseño**: cada PDF se identifica por la huella SHA-256 de su contenido; la carga es un
   *upsert* (`INSERT ... ON CONFLICT`) (D-003).
4. **Salida estructurada con esquema JSON** en `outputConfig` de la Converse API; campos `null` si no aparecen
   (D-004, D-010). Lo que Bedrock no puede validar (rangos) lo validamos en Python, y comparamos el ISIN del PDF
   con el de la web.
5. **Base de datos que se duerme sola** (0 ACU + auto-pausa) para no pagar cuando nadie la usa (D-008).
6. **Repo público, cero credenciales**: OIDC, `.gitignore`, push protection y gitleaks en cada push (D-005, D-009).
7. **Precisión medida** contra 8 KID revisados a mano (D-012).

## Cómo desplegar

Guía completa, paso a paso, en **[docs/pasos-manuales.md](docs/pasos-manuales.md)**. En resumen:

1. **Una vez, en AWS CloudShell:** `bash infra/bootstrap/bootstrap.sh <usuario>/<repo>` → crea el bucket del
   estado, el proveedor OIDC y el rol para GitHub.
2. **En GitHub:** crear las variables `AWS_ROLE_ARN`, `AWS_REGION` y `TF_STATE_BUCKET` (son variables, no secretos).
3. ***Actions → desplegar → Run workflow*:** crea toda la infraestructura y las tablas (~20 min la primera vez).
4. ***Actions → pipeline → Run workflow*:** captura, extrae, carga y evalúa. Primero con `max_extraer = 2`.
5. **Limpieza:** *Actions → destruir* (escribiendo `DESTRUIR`). Coste estimado de una semana: ~10 $.

### Ejecutar en local (opcional)

```bash
python -m venv .venv && .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest                                         # 24 tests, sin AWS
python -m scraper.capturar --destino local               # descarga los KID a datos/ (ignorada por Git)
# Con credenciales de AWS y el .env relleno (ver .env.example):
python -m extraccion.extraer --max 2 && python -m base_datos.cargar
```

## Resultados

Interpretados en [docs/resultados.md](docs/resultados.md). Captura real (30/11/2026): 49 KID encontrados y
descargados (Azvalor 5, Cobas 22, Bestinver 22), 0 errores. Extracción (01/12/2026, Kimi K3.1): 49/49 KID, 0 avisos,
~7 s por KID; precisión 100 % (80/80 campos) en 8 KID verificados a mano contra el PDF.

## Ampliaciones implementadas

- ✅ **Precisión medida** con KID revisados a mano (`extraccion/evaluar.py`).
- ✅ **Tests y validaciones en GitHub**: 24 tests (`pytest`), `terraform validate`, gitleaks.
- 🟡 **Comparar modelos** (preparado, sin ejecutar con un segundo modelo): `pipeline` acepta otro `modelo`; cada modelo guarda sus extracciones en su carpeta
  y `evaluar.py` las puntúa por separado.
- 🟡 **Alertas cuando cambia un KID**: un KID nuevo tiene otra huella y entra como documento nuevo; basta con
  activar el `schedule` comentado en `pipeline.yml` para revisarlo cada semana.

## Seguridad

El repositorio es público: no contiene credenciales ni datos. GitHub Actions accede a AWS mediante OIDC
(credenciales temporales, solo desde `main` de este repo) y gitleaks revisa cada cambio.
Detalle en [docs/seguridad.md](docs/seguridad.md).

## Estructura del repositorio

```
├── CLAUDE.md            Normas para trabajar en el repo (personas y asistentes de IA)
├── ESTADO.md            Estado, reparto, decisiones pendientes y bitácora
├── docs/                Enunciado, arquitectura, decisiones, resultados, presentación, glosario, seguridad, pasos manuales
├── scraper/             Fases 1-2: captura de KIDs → S3 + manifiesto
├── extraccion/          Fase 3: Bedrock con salida estructurada + evaluación de precisión
├── base_datos/          Fase 4: esquema SQL, Data API y carga sin duplicados
├── api/                 Fase 5: FastAPI en Lambda
├── app/                 Fase 6: dashboard Streamlit + Dockerfile
├── infra/               Fase 7: Terraform + bootstrap
├── tests/               Tests automáticos (sin AWS)
└── .github/workflows/   ci, secretos, desplegar, pipeline, destruir
```
