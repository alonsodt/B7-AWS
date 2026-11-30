# Resultados e interpretación

> Cada número va acompañado de una frase que explica qué significa, en lenguaje sencillo.
> Estado: **captura ✅ (datos reales del 30/11/2026)** · extracción, carga y evaluación ⏳ (se rellenan al
> ejecutar el workflow `pipeline` en AWS; ver al final qué copiar de su *Summary*).

---

## 1. Captura (fases 1 y 2) — ✅ ejecutada el 2026-11-30

| Fuente | KID encontrados | Descargados | Bloqueados por robots.txt | Errores |
|---|---:|---:|---:|---:|
| Azvalor | 5 | 5 | 0 | 0 |
| Cobas AM | 22 | 22 | 0 | 0 |
| Bestinver | 22 | 0 | 22 | 0 |
| **Total** | **49** | **27** | **22** | **0** |

Peticiones HTTP: 65 (Azvalor + Cobas) + 24 (Bestinver), con 2 segundos de pausa entre cada una.

**Qué significa:**

- **Cumplimos de sobra el mínimo del enunciado** (15 documentos de 2 fuentes): tenemos **49 KID de 3 gestoras**
  (Azvalor 5, Cobas 22, Bestinver 22).
- **Cobas aporta 22** porque publica un KID por cada **clase** (A, B, C, D) de cada fondo: el mismo
  fondo con distintas comisiones. Azvalor publica un único KID por fondo.
- **Bestinver: 22 KID descargados** (segunda ejecución, 30/11). Su `robots.txt` dice `Disallow: /*.pdf$`, pero sus
  URLs terminan en `?h=0.19`, así que según el estándar la regla no les aplica (decisión D-006, revisada). En la
  primera ejecución los habíamos bloqueado por ser más estrictos que el estándar: el comprobador de robots.txt
  funciona y se puede ajustar con un interruptor.
- **0 errores** y ningún «no es PDF»: las tres recetas de scraping funcionan con las webs actuales. Si una
  gestora cambia su web, el script avisará con «No se ha encontrado ningún KID».
- **Repetir la captura no duplica nada:** los PDF se guardan con su huella SHA-256 como nombre; en una segunda
  ejecución aparecen como `ya_existia`.

**Dificultades que encontramos (material para la exposición):**

1. En Bestinver el texto «Datos Fundamentales» está dentro de un `<span>` dentro del enlace, y
   `find("a", string=...)` de BeautifulSoup no lo encontraba → buscamos por el texto visible completo del enlace.
2. `urllib.robotparser` (la librería estándar de Python) no entiende los comodines `*` y `$` y habría dicho que
   los PDF de Bestinver estaban permitidos → escribimos un comprobador propio con tests.
3. El `robots.txt` de Azvalor responde con un error 418 («soy una tetera», típico de cortafuegos). El estándar
   dice que un error 4xx equivale a «no hay reglas».
4. En Cobas, el ISIN de cada clase está en un bloque `<article class="ficha">` junto a su enlace «PRIIP pdf»:
   hay que leer el bloque entero, no la página, para no mezclar ISIN de distintas clases.

---

## 2. Revisión manual de 8 KID (para medir la precisión) — 🟡 borrador

Antes de ver qué extrae el modelo, revisamos a mano 8 KID (los 5 de Azvalor y 3 de Cobas: Internacional
Clase A, Renta y Selección Clase D). Ya solo esta revisión nos enseñó cosas sobre el problema:

- **Las tablas de los PDF engañan a la extracción de texto clásica.** Al sacar el texto de un KID de Cobas
  con una librería normal (pypdf), justo detrás de «Comisiones de gestión y otros costes…» aparece **0,13 %**,
  pero el valor real es **1,11 %**: el 0,13 % son los *costes de operación* de la fila siguiente. La tabla se
  «desordena» al convertirla a texto. Por eso usamos un LLM que lee el documento, y por eso hay que revisar.
- **Algunos campos son ambiguos de por sí.** El coste de salida en Azvalor figura como «0 %» pero con un 3 % si
  vendes antes de un año; en Cobas solo aparece «4 % si la antigüedad es menor a 1 año». ¿Cuál es «el» coste de
  salida? Criterio que hemos seguido: el porcentaje que el KID pone en la tabla de costes (0 % en Azvalor, 4 % en Cobas).
  Si el modelo «falla» aquí, hay que leer el error antes de culparle.
- **Los nombres no siempre están bien escritos:** el KID de Cobas Selección pone «Seleccíon» (con la tilde mal).
  Por eso la evaluación compara los textos sin tildes ni signos de puntuación.

> ⚠️ La tabla `verdad_manual.csv` es un **borrador** hecho con ayuda de Claude (leyendo el texto y la imagen de
> cada página). **Cada miembro del grupo debe verificar al menos 2-3 KID abriendo el PDF** antes de usarla
> (ver `docs/pasos-manuales.md`). No está en el repo: se sube a S3 (`evaluacion/verdad_manual.csv`).

---

## 3. Extracción con Bedrock (fase 3) — ⏳ pendiente de ejecutar en AWS

Copiar aquí el bloque «RESUMEN» de la fase *extraccion* del Summary del workflow `pipeline`.

| Métrica | Valor | Qué significa |
|---|---|---|
| KID procesados | _…_ | Debería ser 27 |
| Con avisos de validación | _…_ | KID marcados para revisar (campo vacío, valor fuera de rango, ISIN distinto al de la web) |
| Tokens de entrada / salida por KID | _… / …_ | Casi todo es entrada: el modelo «lee» un PDF de 3-8 páginas y «escribe» solo 10 campos |
| Tiempo medio por KID | _… s_ | La primera llamada tarda más (Bedrock compila el esquema) |
| Coste aproximado | _… $_ | tokens × precio del modelo (ver la página de precios de Bedrock) |

**Qué mirar al interpretarlo:** si el ISIN extraído coincide con el que mostraba la web (lo comprobamos
automáticamente, es una validación «gratis»); y si los campos opcionales (clase) salen vacíos donde deben
(Azvalor no tiene clases).

---

## 4. Precisión frente a la revisión manual — ⏳ pendiente

Copiar aquí la tabla de la fase *evaluacion* del Summary del workflow `pipeline`.

| Campo | Aciertos / 8 | % | Comentario |
|---|---|---|---|
| isin | | | |
| nombre_producto | | | |
| nombre_clase | | | |
| gestora | | | |
| fecha_documento | | | |
| sri | | | |
| periodo_mantenimiento_anios | | | |
| gastos_corrientes_pct | | | ¿confunde gastos corrientes con costes de operación? |
| costes_entrada_pct | | | |
| costes_salida_pct | | | campo ambiguo (ver sección 2) |

**Cómo leerlo:** con 8 KID, cada fallo resta 12,5 puntos. Un 87 % significa «falló en 1 de 8». Lo valioso no es
el número sino **entender cada error**: ¿es del modelo, de un PDF raro, o de nuestra tabla manual?

---

## 5. Carga en la base de datos (fase 4) — ⏳ pendiente

Copiar el bloque de la fase *carga*. **Prueba de «sin duplicados» para la exposición:** lanzar el workflow
`pipeline` dos veces. En la segunda, la captura dirá `ya_existia`, la extracción «ya estaban: 27» y la carga
«insertadas: 0 | actualizadas: 27», con el mismo número de filas antes y después.

---

## 6. Lo que dicen los datos (fase 6)

La app calcula estas interpretaciones sola con los datos reales (pestaña «Gráficos e interpretación»).
Apuntar aquí las conclusiones para la exposición:

- **Riesgo:** _(p. ej. «la mayoría de clases tiene SRI 4-5: son fondos de renta variable; Azvalor Capital y
  Cobas Renta, más conservadores, tienen SRI 2-3»)_
- **Gastos:** _(rango de gastos corrientes y cuánto supone en euros sobre 10.000 €)_
- **Clases de un mismo fondo:** _(comparar los gastos de las clases A, B, C y D de un mismo fondo de Cobas:
  invierten en lo mismo, solo cambia el coste. Dato ya revisado: Cobas Internacional Clase A = 1,11 %)_
- **Riesgo vs gastos:** _(correlación y su lectura)_

> Límite de nuestras conclusiones: 27 clases de 2 gestoras «value» españolas **no representan al mercado**.
