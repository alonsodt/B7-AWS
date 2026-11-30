-- =============================================================================
-- schema.sql — Modelo de datos en PostgreSQL (Aurora Serverless v2)
-- =============================================================================
-- Se ejecuta con:  python -m base_datos.crear_tablas
-- Es "idempotente": se puede lanzar las veces que haga falta (CREATE ... IF NOT EXISTS).
--
-- Dos tablas:
--
--   documentos  -> un registro por PDF descargado ("de dónde viene y cuándo").
--   kid         -> un registro por KID extraído con Bedrock (los campos del Anexo A).
--                  Cada fila de `kid` apunta al documento del que salió.
--
-- ¿Por qué separarlas? Porque son cosas distintas: el fichero (su origen) y los datos
-- que contiene. Si repetimos la extracción con otro modelo, el documento no cambia.
--
-- ¿Cómo evitamos DUPLICADOS (requisito del enunciado)?
--   * Cada PDF se identifica por su huella SHA-256: si el fichero es idéntico, la huella
--     es idéntica. La columna `sha256` es UNIQUE: la base de datos impide repetirla.
--   * Cada documento tiene como mucho una extracción: `kid.documento_id` es UNIQUE.
--   * El cargador usa INSERT ... ON CONFLICT ... DO UPDATE ("upsert"): si la fila ya
--     existe, la actualiza en lugar de crear otra.
--
-- Nota: el punto y coma (;) separa sentencias. crear_tablas.py parte el fichero por ";"
-- porque la Data API ejecuta una sentencia cada vez. No uséis ";" dentro de comentarios.
-- =============================================================================

CREATE TABLE IF NOT EXISTS documentos (
    id              BIGSERIAL PRIMARY KEY,           -- número que se asigna solo (1, 2, 3...)
    sha256          CHAR(64)    NOT NULL UNIQUE,     -- huella del PDF -> evita duplicados
    fuente          TEXT        NOT NULL,            -- 'azvalor', 'cobas', 'bestinver'...
    url_ficha       TEXT,                            -- página web del fondo donde estaba el enlace
    url_pdf         TEXT        NOT NULL,            -- URL exacta del PDF descargado
    clave_s3        TEXT        NOT NULL,            -- ruta del PDF dentro del bucket S3
    isin_web        TEXT,                            -- ISIN que mostraba la web (para comprobar)
    clase_web       TEXT,                            -- clase que indicaba la web (p. ej. 'Clase A')
    fecha_descarga  TIMESTAMPTZ NOT NULL,            -- cuándo lo descargamos (con zona horaria)
    creado_en       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS kid (
    id                           BIGSERIAL PRIMARY KEY,
    documento_id                 BIGINT NOT NULL UNIQUE      -- 1 extracción por documento
                                 REFERENCES documentos(id) ON DELETE CASCADE,

    -- Campos del Anexo A (mismos nombres que extraccion/esquema_kid.py)
    isin                         CHAR(12),
    nombre_producto              TEXT,
    nombre_clase                 TEXT,
    gestora                      TEXT,
    fecha_documento              DATE,
    sri                          SMALLINT,
    periodo_mantenimiento_anios  NUMERIC(4,1),
    gastos_corrientes_pct        NUMERIC(6,3),
    costes_entrada_pct           NUMERIC(6,3),
    costes_salida_pct            NUMERIC(6,3),

    -- Control de calidad y trazabilidad de la extracción
    revisar                      BOOLEAN NOT NULL DEFAULT FALSE,  -- TRUE si la validación dio avisos
    avisos                       TEXT,                            -- los avisos, separados por " | "
    evidencias                   JSONB,                           -- frase del PDF que respalda cada campo
    modelo_bedrock               TEXT,                            -- id del modelo usado
    tokens_entrada               INTEGER,
    tokens_salida                INTEGER,
    extraido_en                  TIMESTAMPTZ,                     -- cuándo se hizo la extracción
    cargado_en                   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Índice para buscar rápido por ISIN (la API lo usa en /fondos/{isin}).
CREATE INDEX IF NOT EXISTS idx_kid_isin ON kid (isin);

-- Vista con la versión MÁS RECIENTE de cada clase (ISIN). Si una gestora publica un KID nuevo,
-- tendremos dos documentos para el mismo ISIN; la API y la app enseñan solo el último.
-- DISTINCT ON es una función propia de PostgreSQL: "quédate con la primera fila de cada ISIN
-- según el orden del ORDER BY".
-- Los ::float8 convierten NUMERIC a número decimal normal: la Data API devuelve los NUMERIC
-- como texto ("1.250") y así la API recibe números de verdad (1.25).
CREATE OR REPLACE VIEW kid_actual AS
SELECT DISTINCT ON (k.isin)
       k.isin, k.nombre_producto, k.nombre_clase, k.gestora, k.fecha_documento, k.sri,
       k.periodo_mantenimiento_anios::float8 AS periodo_mantenimiento_anios,
       k.gastos_corrientes_pct::float8       AS gastos_corrientes_pct,
       k.costes_entrada_pct::float8          AS costes_entrada_pct,
       k.costes_salida_pct::float8           AS costes_salida_pct,
       k.revisar, k.avisos, k.modelo_bedrock, k.extraido_en,
       d.fuente, d.url_pdf, d.url_ficha, d.fecha_descarga, d.clase_web, d.isin_web, d.sha256,
       k.evidencias::text AS evidencias   -- como texto JSON: la Data API lo devuelve así sin sorpresas
FROM kid k
JOIN documentos d ON d.id = k.documento_id
WHERE k.isin IS NOT NULL
ORDER BY k.isin, k.fecha_documento DESC NULLS LAST, d.fecha_descarga DESC;
