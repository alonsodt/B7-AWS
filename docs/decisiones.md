# Registro de decisiones

El enunciado permite seguir la solución de referencia o cambiar piezas **siempre que se justifique**,
y el README final debe explicar las decisiones. Aquí las vamos apuntando según las tomamos
(así en la exposición tenemos la «reflexión sobre decisiones y dificultades» ya escrita).

**Formato:** una entrada por decisión. Lo más nuevo arriba. Explicado de forma que lo entienda alguien
que no estaba en la conversación. Cada una dice qué alternativa descartamos: es lo que suele preguntar el profesor.

---

## D-014 · Modelo de extracción: Kimi K3.1 en lugar de Claude Haiku 4.5 · 2026-12-01 · _decidida_

- **Contexto:** queríamos Claude Haiku 4.5 (Anthropic). Opus 5.5 y Haiku 5.5 no estaban disponibles en la cuenta
  («not available for this account»). Haiku 4.5 sí, pero al llamarlo por API: (1) pedía el formulario de caso de uso
  de Anthropic (lo rellenamos) y (2) después falló con `INVALID_PAYMENT_INSTRUMENT`: los modelos de Anthropic se
  contratan a través de **AWS Marketplace**, que exige una tarjeta en la cuenta aunque haya créditos.
- **Decisión:** **Kimi K3.1** (Moonshot AI), perfil `global.moonshotai.kimi-k3.1`. AWS lo sirve directamente (sin
  Marketplace) y se paga con los créditos del máster. Como no acepta PDF, le enviamos el **texto** del PDF (`pypdf`),
  igual que en el taller. Claude sigue funcionando con `--modelo` (a Claude se le envía el PDF entero).
- **Por qué:** no queríamos poner una tarjeta personal en una cuenta de prácticas, y Kimi cumple todos los requisitos
  (salida estructurada incluida). Primera prueba (2 KID de Azvalor): valores iguales a la revisión manual, todas las
  evidencias encontradas en el PDF, ~6 s por KID.
- **Lo que aprendimos (límites reales):** Kimi K3.1 solo existe con el prefijo `global.`; es un modelo que «razona»
  y **no admite `temperature`** (lo quitamos); su razonamiento hace que escriba más tokens de los que lee.
- **Alternativas descartadas:** poner una tarjeta (cargo real fuera de los créditos); usar la cuenta de otro compañero
  (redesplegar todo a un día de la entrega); Amazon Nova Pro (no admite salida estructurada).

## D-013 · Cada dato extraído va con su «evidencia» (la frase del PDF), y la comprobamos · 2026-11-30 · _decidida_

- **Contexto:** en el taller del 19/11 el profesor insistió en pedir al modelo, además de cada dato, el fragmento
  literal del documento de donde lo saca, y en comprobar después que ese fragmento existe.
- **Decisión:** el esquema que va a Bedrock (`ESQUEMA_BEDROCK`) añade `<campo>_evidencia` a cada uno de los 10
  campos. En Python sacamos el texto del PDF con `pypdf` y buscamos cada frase (sin tildes, mayúsculas, espacios
  ni signos, para que no molesten los saltos de línea). Si un dato no tiene una frase que lo respalde, el KID se
  marca `revisar`. Las evidencias se guardan en la columna `kid.evidencias` (JSONB) y la ficha de la app las enseña.
- **Por qué:** es la mejor defensa contra que el modelo «se invente» un dato (regla del enunciado: si no aparece,
  `null`), y permite revisar un KID en segundos sin leer el PDF entero.
- **Alternativas descartadas:** (1) no pedir evidencias: más barato, pero no sabríamos de dónde sale cada dato;
  (2) convertir antes el PDF a Markdown como en el taller: no nos hace falta, porque Bedrock lee el PDF entero
  (texto y tablas) y `pypdf` solo se usa para comprobar las frases.
- **Detalle técnico:** Bedrock admite como máximo **16 campos con varios tipos** (p. ej. `["string", "null"]`).
  Los 10 datos ya usan 10, así que las evidencias son `string` y valen `""` cuando no hay dato (lo descubrimos
  en la primera prueba real: *«too many parameters with union types… limit: 16»*).
- **Límite:** si el texto que saca `pypdf` de una tabla sale desordenado, una evidencia correcta podría no
  encontrarse (falso aviso). Lo veremos con los datos reales y lo apuntaremos en resultados.md.

## D-012 · Medir la precisión con una revisión manual guardada fuera del repo · 2026-11-30 · _decidida_

- **Contexto:** la validación automática dice si un dato es *plausible* (SRI entre 1 y 7), no si es *correcto*.
  Medir la precisión es además una de las ampliaciones del enunciado.
- **Decisión:** tabla `verdad_manual.csv` con 8 KID (5 Azvalor + 3 Cobas) revisados abriendo el PDF, y el script
  `extraccion/evaluar.py` que calcula el % de aciertos por campo. La tabla vive en S3 (`evaluacion/`), no en Git.
- **Por qué fuera del repo:** son datos de los KID y el repo es público (regla 3 del enunciado).
- **Cómo comparamos:** textos sin tildes/puntuación/mayúsculas; números con tolerancia 0,005; vacío = el modelo debe decir `null`.
- **Limitación honesta:** con 8 KID, cada fallo mueve el porcentaje ~12 puntos. Sirve para encontrar problemas, no
  para dar una precisión «oficial».

## D-011 · El pipeline de datos se ejecuta desde GitHub Actions · 2026-11-30 · _decidida_

- **Decisión:** el workflow `pipeline.yml` (botón *Run workflow*) ejecuta captura → extracción → carga → evaluación.
- **Por qué:** nadie del grupo necesita instalar AWS CLI ni tener credenciales en su ordenador; el workflow entra
  con el mismo rol OIDC que el despliegue. Además, el resumen de cada ejecución queda guardado en GitHub (trazabilidad).
- **Alternativa descartada (de momento):** Lambda disparada por S3 (arquitectura por eventos). Es una ampliación
  posible, pero añade complejidad; el script por lotes es lo que propone el taller.

## D-010 · Salida estructurada con `outputConfig.textFormat` (esquema JSON) · 2026-11-30 · _decidida_

- **Contexto:** el enunciado permite «esquema JSON o herramientas en modo estricto», y prohíbe pedir JSON en el prompt.
- **Decisión:** pasamos `ESQUEMA_KID` en `outputConfig.textFormat` (`type: json_schema`) de la Converse API.
  Modelo: ver D-014 (Kimi K3.1; al principio era Claude Haiku 4.5).
- **Por qué:** es la forma más directa: el modelo responde con el JSON y Bedrock garantiza que cumple el esquema.
  Con *tools* estrictas hay que definir una herramienta «falsa» y forzar al modelo a llamarla: funciona igual, pero
  es un rodeo más difícil de explicar.
- **Lo que aprendimos:** Bedrock no admite `minimum`/`maximum` en el esquema → el rango del SRI se valida en Python.
  Y la primera llamada con un esquema nuevo tarda (Bedrock lo «compila»), por eso el timeout es de 300 s.

## D-009 · Rol de GitHub Actions con permisos de administrador, pero muy restringido en QUIÉN lo usa · 2026-11-30 · _decidida_

- **Contexto:** Terraform tiene que crear roles IAM, bases de datos, contenedores, etc.
- **Decisión:** el rol `github-actions-kid-b7` tiene `AdministratorAccess`, pero su política de confianza solo
  acepta tokens de **nuestro repositorio y de la rama `main`** (`sub = repo:alonsodt/B7-AWS:ref:refs/heads/main`).
  Desde julio de 2026 GitHub envía, para repos nuevos, el formato «inmutable» con IDs numéricos
  (`repo:alonsodt@<id-usuario>/B7-AWS@<id-repo>:ref:refs/heads/main`): el rol acepta los dos. Nos falló el primer
  despliegue por esto (`Not authorized to perform sts:AssumeRoleWithWebIdentity`) y lo corregimos en `bootstrap.sh`.
- **Por qué:** acotar permisos uno a uno para Terraform lleva mucho tiempo y es fácil equivocarse. Compensamos
  limitando muy bien quién puede usar el rol: un fork o un pull request de un desconocido no puede.
- **Alternativa descartada:** `PowerUserAccess` + permisos IAM limitados a roles `kid-b7-*`. Más seguro, se apunta
  como mejora si hubiera más tiempo.

## D-008 · Aurora Serverless v2 con 0 ACU mínimas y auto-pausa · 2026-11-30 · _decidida_

- **Decisión:** `min_capacity = 0`, `seconds_until_auto_pause = 1800`, `max_capacity = 2`.
- **Por qué:** con un mínimo de 0,5 ACU la base de datos costaría ~45 $/mes aunque nadie la use. Con 0 ACU,
  si no se usa durante 30 minutos se pausa y solo pagamos el almacenamiento.
- **Coste de la decisión:** la primera consulta tras la pausa tarda 15-30 s. Lo resolvemos con reintentos
  (`DatabaseResumingException` en `base_datos/db.py`) y un mensaje amable en la app.
  **Para la demo:** abrir la app 2 minutos antes de presentar.
- **Credenciales:** `manage_master_user_password` → AWS genera la contraseña y la guarda en Secrets Manager.
  Nunca la vemos. Si la Data API diera problemas con ese secreto, la alternativa sería crear un secreto propio.

## D-007 · ECS Express Mode para la app y Function URL para la API · 2026-11-30 · _decidida_

- **Decisión:** la referencia del taller tal cual. La app solo conoce la URL de la API; no tiene permisos sobre
  la base de datos ni S3 (separación de responsabilidades).
- **Detalle técnico:** desde octubre de 2025 una Function URL pública necesita DOS permisos
  (`lambda:InvokeFunctionUrl` y `lambda:InvokeFunction` con `invoked_via_function_url`). Si falta uno, da 403.

## D-006 · Leemos el robots.txt como dice el estándar: Bestinver sí se descarga · 2026-11-30 · _revisada_

- **Contexto:** el robots.txt de Bestinver dice `Disallow: /*.pdf$` para todos los robots. Sus PDF tienen URLs
  del tipo `...datos_fundamentales.pdf?h=0.19`. El estándar compara las reglas con la ruta **y los parámetros**,
  y `$` significa «aquí termina la URL»; como estas URLs terminan en `?h=0.19`, la regla no les aplica.
  La documentación de Google pone el mismo ejemplo: `/*.php$` no bloquea `/fichero.php?parametros`.
- **Primera versión (descartada):** comparábamos la regla con la ruta **sin parámetros**, más estrictos que el
  estándar, por si la intención de la gestora era bloquear todos sus PDF → los 22 KID de Bestinver quedaban fuera.
- **Decisión actual:** seguimos el estándar → se descargan los KID de Bestinver (3 gestoras en lugar de 2).
- **Por qué cambiamos:** (1) es la lectura correcta del estándar; (2) en el taller del 19/11 el profesor
  descarga estos mismos PDF de Bestinver como ejemplo; (3) Bestinver es la fuente que propone el enunciado.
  La captura sigue siendo responsable: 2 s de pausa entre peticiones, User-Agent que dice quiénes somos y
  nunca descargamos dos veces el mismo PDF (huella SHA-256).
- **Cómo volver atrás:** `COMPARAR_SIN_PARAMETROS = True` en `scraper/robots.py` (y apuntarlo aquí con el motivo).
- **Detalle técnico:** `urllib.robotparser` de Python no entiende los comodines `*` y `$`, por eso escribimos
  nuestro propio comprobador (con tests).

## D-005 · Repositorio público con defensa en capas contra fugas de secretos · 2026-11-22 · _decidida_

- **Contexto:** el profesor tiene que ver el repositorio, así que será **público**. Cualquiera puede leer el código y
  todo su historial, y hay robots que buscan claves de AWS en GitHub.
- **Decisión:** (1) OIDC para GitHub Actions, sin claves permanentes; (2) `.gitignore` que excluye credenciales, estado de
  Terraform y datos; (3) push protection de GitHub; (4) workflow `secretos.yml` con gitleaks en cada push/PR;
  (5) commits con el email *noreply* de GitHub. Detalle en [seguridad.md](seguridad.md).
- **Por qué:** una sola medida puede fallar (un `git add -f`, una clave pegada en un `.py`); varias juntas hacen muy difícil
  que una fuga pase desapercibida. Además, el workflow de gitleaks cuenta como «validaciones en el pipeline de GitHub» (ampliación).

## D-004 · Todos los campos del esquema admiten `null` · 2026-11-22 · _decidida_

- **Contexto:** el Anexo A exige que, si un dato no aparece, quede vacío y el modelo no lo invente.
- **Decisión:** en `extraccion/esquema_kid.py` todos los campos son `tipo | null` y todos están en `required`.
  Los imprescindibles (`isin`, `nombre_producto`, `gestora`, `sri`) se revisan después en Python y, si salen
  a `null`, el KID se marca para revisión manual (`revisar = TRUE`).
- **Por qué:** si forzamos un tipo sin `null`, ante un PDF raro el modelo tendría que inventarse un valor.
- **Alternativa descartada:** hacer obligatorios (sin null) los imprescindibles.

## D-003 · Evitar duplicados con la huella SHA-256 del PDF · 2026-11-22 · _decidida_

- **Contexto:** requisito «evitar duplicados si un documento se procesa dos veces».
- **Decisión:** cada PDF se identifica por el SHA-256 de su contenido: es su nombre en S3
  (`kid/<fuente>/<sha256>.pdf`), `UNIQUE` en la tabla `documentos`, y la carga usa `INSERT ... ON CONFLICT`.
- **Por qué:** la URL puede cambiar aunque el PDF sea el mismo (y al revés: misma URL con un PDF nuevo).
  El contenido es lo que de verdad identifica al documento. Si una gestora publica un KID nuevo, entra como
  documento nuevo y la vista `kid_actual` muestra solo el más reciente de cada ISIN.

## D-002 · Manifiesto en JSON Lines + metadatos en cada objeto de S3 · 2026-11-22 · _decidida_

- **Decisión:** cada ejecución del scraper escribe `manifiestos/<fecha-hora>.jsonl` (una línea por KID, con su
  estado: nuevo, ya_existia, bloqueado_robots, error) y cada PDF lleva en S3 sus metadatos (fuente, URL, fecha, ISIN web).
- **Por qué:** el manifiesto cuenta qué pasó en cada ejecución; los metadatos hacen que cada PDF «se explique solo».

## D-001 · Seguimos la arquitectura de referencia de los talleres · 2026-11-22 · _decidida_

- **Decisión:** Python + requests/BS4 → S3 → Bedrock (Converse) → Aurora PostgreSQL Serverless v2 (Data API)
  → FastAPI en Lambda → Streamlit en ECS Express → Terraform + GitHub Actions (OIDC).
- **Por qué:** el objetivo principal es aprender; seguir lo que explica el profesor nos permite entender cada
  pieza y pedir ayuda en clase. Nos hemos desviado solo donde hay un motivo, apuntado arriba.
