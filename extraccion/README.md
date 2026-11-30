# extraccion/ — Fase 3: Extracción con IA (Amazon Bedrock)

**Qué hace:** envía cada PDF de S3 a un modelo de Bedrock y obtiene los campos del Anexo A **con salida
estructurada**: el modelo está obligado a responder siguiendo el esquema de [`esquema_kid.py`](esquema_kid.py).

```bash
python -m extraccion.extraer --max 2      # ¡primero una prueba pequeña!
python -m extraccion.extraer              # el resto (no repite los ya extraídos)
python -m extraccion.extraer --modelo <otro-id>   # comparar modelos: cada uno guarda en su carpeta
python -m extraccion.evaluar              # precisión frente a la revisión manual (S3: evaluacion/verdad_manual.csv)
```
(Lo normal es lanzarlo desde GitHub: *Actions → pipeline*.)

## La regla clave del enunciado

> ❌ NO vale: escribir en el prompt «devuélveme un JSON con estos campos» y luego hacer `json.loads(texto)`.
>
> ✅ Lo que hacemos: pasar el esquema en `outputConfig.textFormat` (`type: json_schema`) de la **Converse API**.
> Bedrock restringe lo que el modelo puede generar: la respuesta **cumple el esquema por construcción**.

## Ficheros

| Fichero | Qué hace |
|---|---|
| `esquema_kid.py` | El esquema JSON del Anexo A (fuente de verdad) + `validar_kid()` (rangos y campos imprescindibles) |
| `extraer.py` | Lee PDF de S3 → Bedrock → valida → guarda `extracciones/<modelo>/<sha256>.json` |
| `evaluar.py` | Compara con la revisión manual y calcula el % de aciertos por campo |

## Defensa en capas (por qué nos fiamos, y hasta dónde)

1. **Esquema en Bedrock**: claves y tipos garantizados; `null` permitido para no forzar inventos.
2. **Instrucciones**: «usa solo lo que aparece en el documento; si no aparece, null».
3. **Validación en Python**: SRI 1-7, costes 0-10 %, periodo 0-30 años (Bedrock no admite `minimum`/`maximum`),
   campos imprescindibles no vacíos.
4. **Comprobación cruzada**: ISIN del PDF vs. ISIN que mostraba la web.
5. **Evidencias**: el modelo cita la frase del PDF de donde sale cada dato (`<campo>_evidencia`) y comprobamos
   con `pypdf` que esa frase existe en el documento (D-013).
6. **Precisión medida** contra KID revisados a mano.

Si 3, 4 o 5 detectan algo, el KID se marca `revisar = TRUE` y la app lo enseña.

## Pasos previos en AWS

- Comprobar en la consola de Bedrock (eu-west-1) que Claude Haiku 4.5 está disponible (la primera vez Anthropic
  pide un formulario de caso de uso). Ver [docs/pasos-manuales.md](../docs/pasos-manuales.md).
