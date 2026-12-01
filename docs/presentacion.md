# Exposición (5 min + 5 min de preguntas)

Guion para el taller 3. Tres personas → cada una cuenta una parte, pero **todos tenemos que poder responder
cualquier pregunta** (regla del enunciado). Por eso al final hay una batería de preguntas probables con respuesta.

## Antes de empezar (checklist)

- [ ] 2 minutos antes: abrir la app (la base de datos se despierta en ~30 s) y `<API>/docs`.
- [ ] Pestañas abiertas: app, API `/docs`, GitHub Actions (última ejecución de `pipeline`), este guion.
- [ ] Plan B sin red: capturas de la app, del Summary de `pipeline` y del de `desplegar`.

## Guion (≈ 5 minutos)

| Tiempo | Quién | Qué se cuenta | Qué se enseña |
|---|---|---|---|
| 0:00-0:45 | Persona 1 | **El problema**: los KID son obligatorios, tienen estructura común pero están «encerrados» en PDF distintos en cada web. Objetivo: de PDF a datos consultables. | Un PDF de KID |
| 0:45-1:45 | Persona 1 | **Captura**: una receta por gestora; Cobas tiene 4 clases por fondo. **robots.txt**: lo leemos como el estándar (Bestinver: `/*.pdf$` no bloquea `...pdf?h=0.19`), con pausas y sin repetir descargas. Resultado: 49 KID de 3 gestoras. Huella SHA-256 = sin duplicados. | Resumen de la fase de captura en el Summary del workflow |
| 1:45-3:00 | Persona 2 | **Extracción con IA**: Converse API + **salida estructurada** (el esquema va en `outputConfig`, no en el prompt). `null` si no aparece. **Evidencias**: el modelo cita la frase del PDF de cada dato y comprobamos que existe. Validación extra: rangos y ISIN del PDF vs. ISIN de la web. **Precisión** frente a 8 KID revisados a mano; ejemplo del 0,13 % vs 1,11 %. | `esquema_kid.py` + tabla de precisión |
| 3:00-4:15 | Persona 3 | **Datos y despliegue**: Aurora que se duerme sola, Data API (sin contraseñas en el código), API en Lambda, app en ECS. Todo con Terraform desde GitHub Actions con OIDC (repo público, cero claves). | Demo en vivo de la app: filtros, gráficos con su interpretación, ficha de un fondo con sus evidencias y enlace al PDF |
| 4:15-5:00 | Persona 3 | **Reflexión**: qué aprendimos y qué haríamos con más tiempo (Lambda por eventos, permisos más finos para el rol, más gestoras). | — |

## Dificultades que merece la pena contar

1. **El robots.txt de Bestinver**: la librería estándar de Python no entiende `*` y `$`, y al principio lo leímos
   más estricto que el estándar (lo corregimos al revisarlo: D-006).
2. **Las tablas de los PDF se desordenan** al extraer el texto (el 0,13 % que en realidad es 1,11 %): por eso un LLM
   que «lee» el documento es mejor que un parser de texto, y por eso hay que medir.
3. **Campos ambiguos**: el coste de salida «0 % pero 3 % si antes de un año». Definir la «verdad» también es trabajo.
4. **Bedrock no admite `minimum`/`maximum`** en el esquema → validación en dos capas.
5. **Coste vs. comodidad**: base de datos con auto-pausa (barata, pero tarda 30 s en despertar).

## Preguntas probables (con respuesta corta)

**¿Por qué salida estructurada y no pedir JSON en el prompt?**
Con el prompt el modelo *suele* hacer caso, pero puede añadir texto, cambiar nombres de claves o tipos. Con
`outputConfig`, Bedrock restringe la generación para que cumpla el esquema: es una garantía, no una petición.

**Si Bedrock garantiza el esquema, ¿por qué hacéis `json.loads`?**
Porque la respuesta llega como texto JSON y hay que convertirla en un diccionario de Python. Lo prohibido es
*confiar en el prompt* para el formato; aquí el formato lo garantiza Bedrock.

**¿Cómo evitáis duplicados?**
Tres niveles: el nombre del PDF en S3 es su SHA-256; `documentos.sha256` es `UNIQUE`; la carga es un upsert
(`ON CONFLICT DO UPDATE`). Demostración: lanzar el pipeline dos veces → «insertadas 0, actualizadas 49» (los 49 KID ya están en la base de datos).

**¿Qué pasa si una gestora publica un KID nuevo?**
Cambia la huella → entra como documento nuevo. La vista `kid_actual` enseña solo el más reciente por ISIN
(`DISTINCT ON`), y el histórico se conserva.

**¿Qué pasa si el modelo se inventa un dato?**
El esquema permite `null` y las instrucciones prohíben inventar. Además: validación de rangos, comprobación de
campos imprescindibles y del ISIN contra la web → si algo no cuadra, `revisar = TRUE` y se ve en la app.

**¿Cómo entra GitHub en AWS sin claves?**
OIDC: GitHub firma un token que dice «soy un workflow de alonsodt/B7-AWS en main»; AWS lo verifica y le presta
un rol durante una hora. El rol solo acepta ese repo y esa rama.

**El rol tiene AdministratorAccess, ¿no es peligroso?**
Es una concesión por tiempo (Terraform crea roles, bases de datos…). Lo compensamos limitando quién puede usarlo.
Con más tiempo: permisos acotados a los recursos `kid-b7-*` (D-009).

**¿Por qué Data API y no una conexión normal a PostgreSQL?**
No hay que meter la Lambda en la VPC ni gestionar contraseñas: SQL por HTTPS con permisos IAM; la contraseña está
en Secrets Manager y nunca la vemos. La base de datos no acepta conexiones de red de nadie.

**¿Cuánto cuesta?**
~10 $ la semana; lo más caro es la app (corre 24 h). Bedrock, menos de 1 $ por pasada completa. Alerta de
presupuesto activada y workflow `destruir` para limpiar.

**¿Bestinver no estaba prohibida por robots.txt?**
Su regla es `Disallow: /*.pdf$` (el PDF termina en `.pdf`). Las URLs reales acaban en `?h=0.19`, así que según el
estándar no les aplica y se descargan los 22 KID (D-006). Si el criterio fuera más estricto, hay un interruptor
(`COMPARAR_SIN_PARAMETROS` en `scraper/robots.py`) y quedarían las otras dos gestoras (27 KID).

**¿Cómo sabéis que funciona sin desplegar?**
20 tests automáticos con Bedrock y base de datos *simulados* en cada push (`ci.yml`), `terraform validate`, y
el workflow de despliegue comprueba `/health` al terminar.

**¿Qué precisión tiene?**
Provisional: 80/80 campos (100 %) en 8 KID (5 de Azvalor y 3 de Cobas), con Kimi K3.1. De esos 8, 3 (Azvalor
Internacional, Managers e Iberia) están verificados abriendo el PDF y coinciden; el resto de la tabla empezó
como borrador y se sigue verificando. Por eso se presenta como provisional; además 8 KID es una muestra pequeña
y ninguno es de Bestinver. Caso destacado: Cobas
Internacional A, donde una extracción de texto clásica daba 0,13 % y el valor correcto es 1,11 %.
