# ESTADO del proyecto

> **Última actualización:** 2026-12-02 · **por:** Raúl
>
> Este fichero es el «tablero» del grupo. Léelo antes de empezar y actualízalo al terminar
> (instrucciones en [CLAUDE.md §8](CLAUDE.md#8-al-terminar-una-tarea--actualiza-estadomd)).

## En una frase

**Funcionando de principio a fin en AWS**: 49 KID de 3 gestoras extraídos con Kimi K3.1 (D-014), cargados en
PostgreSQL y visibles en la API y la app (URLs en el README). Revisión manual verificada (8/8) y subida a S3. Falta: **entregar el 02/12 antes de las 23:59** → ensayar. Infraestructura encendida (~2 €/día): **destruir después de la exposición del jueves**. Todo explicado en [docs/pasos-manuales.md](docs/pasos-manuales.md).

> ⚠️ **El repositorio es PÚBLICO.** Antes de tu primer commit lee [docs/seguridad.md](docs/seguridad.md):
> nada de claves, `.env`, `*.tfstate` ni datos de los KID en Git.

## Fechas clave

| Fecha | Qué | Estado |
|---|---|---|
| **mié 2026-12-02** | **Entrega** por el aula virtual (repo + URLs de app y API + integrantes) | ⏳ |
| **jue 2026-12-03** | **Exposición** (5 min + 5 min de preguntas, demo en directo) | ⏳ guion en [docs/presentacion.md](docs/presentacion.md) |

## Integrantes y reparto

| Persona | Usuario GitHub | Parte en la exposición (propuesta) | Además |
|---|---|---|---|
| Alonso | `alonsodt` | 1 · Problema + captura | Bootstrap AWS y variables de GitHub |
| Pietro | `piettro` (confirmar) | 2 · Extracción con IA + precisión | Verificar 3 KID de la revisión manual |
| Raúl | _pendiente_ | 3 · Datos, despliegue y demo | Verificar 2-3 KID de la revisión manual |

**Todos tenemos que poder explicar todas las partes.** Tarea para cada uno antes del jueves: leer el código de las
otras dos partes (está muy comentado) y las respuestas de [docs/presentacion.md](docs/presentacion.md#preguntas-probables-con-respuesta-corta).
Si algo no se entiende, preguntadle a vuestro Claude: «explícame `base_datos/cargar.py` como si fuera la primera vez que veo SQL».

## Dirección que hemos tomado

1. **Arquitectura de referencia de los talleres**, con desviaciones justificadas en [docs/decisiones.md](docs/decisiones.md).
2. **Fuentes: Azvalor (5 KID), Cobas (22) y Bestinver (22) = 49 KID.** El `robots.txt` se lee como dice el estándar
   (D-006, revisada el 30/11 tras ver que el profesor descarga Bestinver en el taller).
3. **Todo se ejecuta desde GitHub Actions** (desplegar, pipeline, destruir): nadie necesita credenciales de AWS
   en su ordenador (D-011).
4. **Ampliaciones hechas:** precisión vs. revisión manual, tests + validaciones en GitHub, preparado para comparar modelos.

## Fases y tareas

Leyenda: ⬜ pendiente · 🟡 en curso · ✅ hecho

| # | Fase | Tarea | Responsable | Estado |
|---|---|---|---|---|
| 0 | Organización | Repo, CLAUDE.md, ESTADO.md, seguridad, repo público | Alonso | ✅ |
| 0 | Organización | Invitar a Pietro y Raúl | Alonso | ✅ |
| 1 | Captura | Inspección de las 3 webs y `robots.txt` | Alonso (+Claude) | ✅ |
| 1 | Captura | Scrapers Azvalor, Cobas y Bestinver (`scraper/`) — probados en local: 49 KID | Alonso (+Claude) | ✅ |
| 2 | Almacenamiento | Subida a S3 con metadatos + manifiesto `jsonl` | Alonso (+Claude) | ✅ |
| 3 | Extracción | Esquema + `extraer.py` (Converse + `outputConfig`) | Alonso (+Claude) | ✅ |
| 3 | Extracción | `evaluar.py` + revisión manual de 8 KID | Alonso (+Claude) | ✅ |
| 4 | Base de datos | `schema.sql`, `db.py` (Data API), `cargar.py` (upsert) | Alonso (+Claude) | ✅ |
| 5 | API | FastAPI + Mangum (`api/`) | Alonso (+Claude) | ✅ |
| 6 | App | Streamlit con interpretaciones + Dockerfile (`app/`) — probada en local con datos de prueba | Alonso (+Claude) | ✅ |
| 7 | IaC | Terraform completo (`infra/`), `terraform validate` OK | Alonso (+Claude) | ✅ |
| 7 | IaC | Workflows `ci`, `desplegar`, `pipeline`, `destruir` | Alonso (+Claude) | ✅ (`ci` en verde) |
| 7 | IaC | Bootstrap en CloudShell + 3 variables en GitHub ([pasos A-B](docs/pasos-manuales.md)) | | ✅ |
| 7 | IaC | Ejecutar `desplegar` ([paso C](docs/pasos-manuales.md#c-desplegar-25-min-casi-todo-esperar)) | | ✅ |
| 8 | Datos | Ejecutar `pipeline` (2 KID → todos → repetir para demostrar «sin duplicados») ([paso D](docs/pasos-manuales.md#d-ejecutar-el-pipeline-de-datos-10-min)) | | ✅ |
| 8 | Datos | Verificar la revisión manual, subirla a S3 y evaluar ([paso E](docs/pasos-manuales.md#e-revisión-manual-y-precisión-30-min-repartido-entre-los-tres)) | Todos | ✅ |
| 9 | Entrega | Rellenar `docs/resultados.md` (secciones 3-6) con la interpretación | | ✅ |
| 9 | Entrega | README: apellidos y URLs | | ✅ |
| 9 | Entrega | Entregar en el aula virtual | | ⬜ |
| 9 | Entrega | Ensayo de la exposición + capturas de plan B | Todos | ⬜ |
| 9 | Entrega | `destruir` **después** de la exposición | | ⬜ |

## Decisiones pendientes

| Decisión | Opciones | Quién / cuándo |
|---|---|---|
| ¿Qué cuenta de AWS usamos? | Una para todo el grupo | Grupo, **ya** |
| ¿Comparamos un segundo modelo? | Lanzar `pipeline` con otro `modelo` y `evaluar` | Si sobra tiempo tras desplegar |

## Riesgos y cosas a vigilar

- **Desplegado y probado en AWS real** (01/12/2026): 49 KID extraídos y cargados, API y app respondiendo. Errores
  típicos de despliegue en [infra/README.md](infra/README.md#si-algo-falla).
- **Coste:** la app en ECS corre 24 h (~1 $/día). Alerta de presupuesto + `destruir` tras la exposición.
- **Demo:** la base de datos se duerme a los 30 min; abrir la app 2 minutos antes de presentar.
- **La tabla de revisión manual** está solo en el ordenador de Alonso (`datos/evaluacion/`, ignorada por Git): compartirla
  por un canal privado.
- **Dudas del enunciado a confirmar con el profesor:**
  - Los mínimos aparecen como `[[2]]` fuentes y `[[15]]` documentos (¿son definitivos?). Cumplimos con margen: 49 KID de 3 fuentes.
  - El apartado 7 dice «cada estudiante deberá entregar», pero la práctica es por grupos: ¿una entrega por grupo?

## Bitácora

_Lo más nuevo arriba. Formato: `AAAA-MM-DD · persona · qué se hizo → qué queda`._

- 2026-12-02 · Alonso (+Claude) · Verificados a mano los 5 KID que faltaban (Azvalor Capital y Blue Chips, Cobas
  Internacional A, Renta y Selección D): todo coincide. Tabla subida a S3 y `pipeline` relanzado: **80/80 (100 %)**
  calculado en AWS → entregar y ensayar.

- 2026-12-02 · Raúl (+Claude) · **Revisión manual completa (8/8)**: Alonso revisa los KID restantes, todo coincide, y
  sube `verdad_manual.csv` a S3. Se corrigen textos desfasados (tests, nº de KID, tabla de fases)
  → entregar (lo sube una sola persona) y ensayar.
- 2026-12-01 · Alonso (+Claude) · Retoques de la app: nombres cortos de gestora (Azvalor / Bestinver / Cobas) en
  filtros, tabla y gráficos (el nombre completo sigue en la ficha y en la BD) y «—» en vez de «None» en la columna
  Clase → revisar la app desplegada.
- 2026-12-01 · Raúl (+Claude) · **Verificados a mano 3 KID de la revisión** (Azvalor Internacional, Managers e Iberia):
  los 5 campos coinciden con el PDF. Actualizados `docs/resultados.md`, README y `docs/presentacion.md`
  → faltan 5 KID por verificar (Azvalor Capital y Blue Chips, Cobas Internacional A, Renta y Selección D), subir la
  tabla a S3 y relanzar `pipeline`.
- 2026-12-01 · Raúl (+Claude) · Actualiza `docs/presentacion.md` (Bestinver incluida, 49 KID, precisión real) y los
  riesgos de este fichero → verificar `verdad_manual.csv`, apellidos en el README, entregar el 02/12.

- 2026-12-01 · Alonso (+Claude) · **Pipeline completo en AWS**: 49/49 KID extraídos, 0 avisos, 49 filas en la BD
  (la prueba con 2 + 47; los 2 primeros no se duplicaron). Precisión provisional 80/80 campos en 8 KID (borrador).
  Claude Haiku exigía tarjeta (Marketplace) → **Kimi K3.1** (D-014). Arreglos: máx. 16 campos `null` en el esquema,
  sin `temperature`, `--max` cuenta intentos. Resultados interpretados en docs/resultados.md
  → verificar verdad_manual.csv (2-3 KID cada uno, mejor alguno de Bestinver) y subirla a S3.
- 2026-11-30 · Alonso (+Claude) · **Desplegado en AWS** (workflow `desplegar` en verde, ~9 min). Primer intento fallido:
  GitHub usa ahora la identidad «inmutable» con IDs (`repo:usuario@ID/repo@ID:...`) y el rol solo aceptaba la antigua
  → `bootstrap.sh` acepta las dos (D-009). API `/health` OK y conectada a la BD (vacía); app HTTP 200.
  → mañana: workflow `pipeline` con `max_extraer = 2`, comprobar evidencias, y después todos.
- 2026-11-30 · Alonso (+Claude) · **Tras leer las transcripciones de los talleres**: Bestinver activado (D-006 revisada,
  49 KID de 3 gestoras) y **evidencias** por campo con verificación en el PDF (D-013: esquema, BD, API y app).
  Arranque de AWS hecho (bootstrap + 3 variables en GitHub); Bedrock: solo Claude Haiku 4.5 disponible en la cuenta
  (Opus 5.5 y Haiku 5.5 dan «not available for this account»). Entrega: 02/12 a las 23:59, estricto
  → lanzar *desplegar* y después *pipeline* (primero 2 KID).
- 2026-11-30 · Alonso (+Claude) · **Pipeline completo implementado**: scrapers (27 KID reales en local; Bestinver bloqueado
  por robots.txt), extracción Bedrock con salida estructurada, Data API con reintentos, upsert, API FastAPI, app Streamlit
  con interpretaciones, Terraform (S3, Aurora, Lambda, ECS Express), workflows ci/desplegar/pipeline/destruir, 20 tests,
  evaluación de precisión y borrador de revisión manual de 8 KID. Docs: decisiones D-006 a D-012, resultados de la captura,
  pasos manuales detallados, guion de la exposición.
  → Queda: bootstrap AWS + variables GitHub → desplegar → pipeline → verificar revisión manual → resultados → ensayo.
- 2026-11-22 · Alonso · Repo publicado en https://github.com/alonsodt/B7-AWS (público). Workflow `secretos` en verde.
- 2026-11-22 · Alonso · Integrantes: Alonso, Pietro y Raúl. Repo público → `docs/seguridad.md`, `docs/pasos-manuales.md`,
  workflow `secretos.yml` (gitleaks), normas de seguridad en `CLAUDE.md`.
- 2026-11-22 · Alonso · Creado el repositorio: estructura, `CLAUDE.md`, `ESTADO.md`, docs y borradores del esquema.
