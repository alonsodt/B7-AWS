# Resultados e interpretación

> Cada número va acompañado de una frase que explica qué significa, en lenguaje sencillo.
> Estado: **captura ✅ (30/11/2026) · extracción ✅ · carga ✅ (01/12/2026, 49 KID con Kimi K3.1)** ·
> precisión ✅ (100 %, 80/80 campos, en 8 KID verificados a mano por el grupo).

---

## 1. Captura (fases 1 y 2) — ✅ ejecutada el 2026-11-30

| Fuente | KID encontrados | Descargados | Bloqueados por robots.txt | Errores |
|---|---:|---:|---:|---:|
| Azvalor | 5 | 5 | 0 | 0 |
| Cobas AM | 22 | 22 | 0 | 0 |
| Bestinver | 22 | 22 | 0 | 0 |
| **Total** | **49** | **49** | **0** | **0** |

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

**Dificultades que encontramos:**

1. En Bestinver el texto «Datos Fundamentales» está dentro de un `<span>` dentro del enlace, y
   `find("a", string=...)` de BeautifulSoup no lo encontraba → buscamos por el texto visible completo del enlace.
2. `urllib.robotparser` (la librería estándar de Python) no entiende los comodines `*` y `$` y habría dicho que
   los PDF de Bestinver estaban permitidos → escribimos un comprobador propio con tests.
3. El `robots.txt` de Azvalor responde con un error 418 («soy una tetera», típico de cortafuegos). El estándar
   dice que un error 4xx equivale a «no hay reglas».
4. En Cobas, el ISIN de cada clase está en un bloque `<article class="ficha">` junto a su enlace «PRIIP pdf»:
   hay que leer el bloque entero, no la página, para no mezclar ISIN de distintas clases.

---

## 2. Revisión manual de 8 KID (para medir la precisión) — ✅ 8 de 8 verificados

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

> ⚠️ La tabla `verdad_manual.csv` empezó como **borrador** hecho con ayuda de Claude (leyendo el texto y la imagen
> de cada página). **Cada miembro del grupo debe verificar al menos 2-3 KID abriendo el PDF** antes de usarla
> (ver `docs/pasos-manuales.md`). No está en el repo: se sube a S3 (`evaluacion/verdad_manual.csv`).
>
> **Verificación (01-02/12/2026):** el grupo ha abierto los PDF y comprobado **los 8 KID**; todos coinciden con la
> tabla. En Azvalor la tabla de costes pone 0 % de salida y el texto añade un 3 % si se vende antes de un año
> (criterio del grupo: se usa la tabla).

---

## 3. Extracción con Bedrock (fase 3) — ✅ ejecutada el 2026-12-01 con Kimi K3.1

| Métrica | Valor | Qué significa |
|---|---|---|
| KID procesados | **49 de 49** (2 en la prueba + 47) | Ningún fallo: el esquema y las evidencias funcionan con los 3 formatos de KID |
| Con avisos de validación | **0** | Ningún campo imprescindible vacío, ningún valor fuera de rango, ningún ISIN distinto al de la web y **todas las evidencias encontradas en el PDF** |
| Tokens de entrada / salida por KID | **1.420 / 2.015** (media) | Kimi escribe *más* de lo que lee: además de los 10 campos y sus evidencias, «razona» antes de responder, y ese razonamiento también cuenta (y se paga) |
| Tiempo medio por KID | **7,0 s** | 49 KID en unos 6 minutos. Los de Cobas (más largos) tardan ~9 s; los de Bestinver ~5 s |
| Coste | **céntimos** (≈ 70.000 tokens de entrada y 98.000 de salida en total) | Se paga con los créditos del máster. El importe exacto se ve en *Billing* al día siguiente |

**Cómo llegamos aquí (dificultades reales, D-014):** con Claude Haiku 4.5 Bedrock pidió primero el formulario de
caso de uso de Anthropic y después rechazó la llamada por `INVALID_PAYMENT_INSTRUMENT` (Claude se contrata por AWS
Marketplace, que exige tarjeta). Pasamos a **Kimi K3.1**, que AWS sirve directamente. Por el camino descubrimos
tres límites que no salían en ningún tutorial: máximo **16 campos `null`** en el esquema, Kimi **no admite
`temperature`**, y solo existe con el prefijo **`global.`**.

**Límite:** 0 avisos no garantiza 0 errores: un valor puede tener una evidencia real y aun así ser el dato
equivocado (p. ej. coger una fila vecina de una tabla). Por eso medimos la precisión en la sección 4.

---

## 4. Precisión frente a la revisión manual — ✅ 8 de 8 KID verificados

Comparación de los 8 KID revisados a mano con lo que devuelve la API:

| Campo | Aciertos / 8 | % |
|---|---|---|
| isin, nombre_producto, nombre_clase, gestora, fecha_documento | 8 / 8 cada uno | 100 % |
| sri, periodo_mantenimiento_anios | 8 / 8 cada uno | 100 % |
| gastos_corrientes_pct | 8 / 8 | 100 % |
| costes_entrada_pct, costes_salida_pct | 8 / 8 cada uno | 100 % |
| **Total** | **80 / 80** | **100 %** |

**Qué significa:** en los 8 KID revisados el modelo no ha fallado ningún campo. En particular acierta el
**1,11 %** de gastos de Cobas Internacional A, justo el caso en que la extracción de texto clásica se equivocaba
(0,13 %, ver sección 2): Kimi lee la tabla en su contexto aunque le llegue como texto.

**Límites de este resultado:**
1. La tabla empezó como borrador hecho con ayuda de Claude y después el grupo la verificó abriendo los PDF.
2. **8 KID es muy poco**: con esta muestra solo se puede decir que la precisión es alta, no que sea perfecta.
   Ninguno es de Bestinver.
3. Con la tabla en S3 (`evaluacion/verdad_manual.csv`), el workflow `pipeline` repite este cálculo y lo muestra
   en su *Summary*. **Comprobado el 02/12/2026** en AWS: «KID revisados a mano: 8 · TOTAL 80/80 (100 %)», el mismo
   resultado que en local. En esa ejecución no se extrajo nada nuevo (0 procesados, 49 ya estaban) y la carga
   actualizó las 49 filas sin crear ninguna (otra prueba de que no hay duplicados).

### Comparación con otros modelos (02/12/2026)

Los mismos 49 PDF, el mismo esquema y las mismas instrucciones. El segundo modelo solo extrae y se evalúa: la base
de datos y la app siguen con Kimi.

| Modelo | Aciertos (8 KID) | KID con avisos (de 49) | Tiempo medio por KID |
|---|---|---|---|
| Kimi K3.1 (`global.moonshotai.kimi-k3.1`) | **80 / 80 (100 %)** | 0 | 7,0 s |
| Qwen3 32B (`qwen.qwen3-32b-v1:0`) | 77 / 80 (96 %) | 10 | 2,4 s |
| gpt-oss 120B (`openai.gpt-oss-120b-1:0`) | no evaluable | no evaluable | no evaluable |

- **Qwen es unas tres veces más rápido, pero falla más.** Sus 3 errores: escribe el texto «null» en lugar de dejar
  vacía la clase (Azvalor Managers), da la fecha 2023-02-03 en vez de 2025-12-31 (Cobas Internacional A) y 0,4 % de
  gastos en vez de 0,31 % (Cobas Renta).
- **gpt-oss se descarta:** en la prueba con 2 KID la respuesta no llegó como JSON en ninguno de los dos.
- **Conclusión:** se mantiene Kimi K3.1. La comparación es de una sola ejecución sobre 8 KID revisados.

---

## 5. Carga en la base de datos (fase 4) — ✅ ejecutada el 2026-12-01

| | documentos | kid |
|---|---:|---:|
| Antes de la prueba con 2 KID | 0 | 0 |
| Después de la prueba | 2 | 2 |
| Después de la ejecución completa | **49** | **49** |

**Prueba de «sin duplicados»:** en la ejecución completa, los 2 KID de la prueba aparecieron como «ya estaban» en
la extracción y como «actualizadas: 2» en la carga (no «insertadas»): la base de datos pasó de 2 a 49 filas, no a 51.
Es el *upsert* por huella SHA-256 funcionando (D-003). La base de datos estaba en pausa y tardó unos 10 s en despertar.

---

## 6. Lo que dicen los datos (fase 6)

La app calcula estas interpretaciones sola con los datos reales (pestaña «Gráficos e interpretación»).
Conclusiones principales:

- **Riesgo:** el SRI más habitual es **4** (30 de 49 clases). 5 clases tienen SRI 5 (3 de Azvalor y Bestinver
  Consumo Global y Latam) y 11 están en 1-2 (fondos de renta fija y monetarios de Bestinver, Azvalor Capital).
  Lectura: son sobre todo fondos de acciones, que suben y bajan más; un SRI alto no es «peor fondo».
- **Gastos:** del **0,20 %** (Bestinver Corto Plazo, clase B) al **2,31 %** (Azvalor Managers). Sobre 10.000 €
  invertidos, esa diferencia son **~211 € al año**, y año tras año se acumula.
- **Clases de un mismo fondo:** Cobas Internacional tiene 4 clases que invierten exactamente en lo mismo, pero
  cuestan 1,11 % (A), 1,37 % (B), 1,62 % (C) y 1,87 % (D). Mismo fondo y mismo riesgo (SRI 4); entre la A y la D
  hay **76 € al año por cada 10.000 €**. Elegir bien la clase importa tanto como elegir el fondo.
- **Riesgo vs gastos:** correlación de **0,81**: en nuestra muestra, los fondos con más riesgo (renta variable)
  cobran más que los de menos riesgo (renta fija). Tiene sentido: gestionar acciones cuesta más.

> Límite de nuestras conclusiones: 49 clases de 3 gestoras «value» españolas **no representan al mercado**,
> y muchas clases son del mismo fondo (no son 49 observaciones independientes).
