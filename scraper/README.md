# scraper/ — Fases 1 y 2: Captura de los KID y almacenamiento

**Qué hace:** recorre las webs de las gestoras, encuentra los enlaces a los PDF de los KID, comprueba `robots.txt`,
los descarga con pausas, los guarda (en local o en S3) y apunta en un **manifiesto** qué pasó con cada uno.

```bash
python -m scraper.capturar --destino local                     # prueba: guarda en datos/ (ignorada por Git)
python -m scraper.capturar --destino s3                        # el de verdad (necesita S3_BUCKET y credenciales)
python -m scraper.capturar --destino local --fuentes cobas --max-por-fuente 3
```

## Ficheros

| Fichero | Qué hace |
|---|---|
| `robots.py` | Lee `robots.txt` y decide si una URL se puede descargar (con comodines `*` y `$`, que `urllib.robotparser` no entiende) |
| `red.py` | Descargas «educadas»: User-Agent del proyecto, 2 s de pausa, reintentos con espera creciente |
| `fuentes.py` | Una «receta» por gestora para encontrar los enlaces a los KID |
| `almacen.py` | Guarda en local o en S3 (con metadatos) y escribe el manifiesto |
| `capturar.py` | Script principal + resumen final con interpretación |

## Fuentes (inspeccionadas el 30/11/2026)

| Gestora | Receta | KID | Resultado |
|---|---|---:|---|
| Azvalor | `/fondos/` → ficha → enlace «Folleto simplificado (DFP)» (la URL lleva fecha: se lee del HTML) | 5 | ✅ descargados |
| Cobas AM | `/productos/` → ficha → un `<article class="ficha">` por clase con su ISIN y «PRIIP pdf» | 22 | ✅ descargados |
| Bestinver | `/fondos-de-inversion/` → ficha → enlace «Datos Fundamentales» | 22 | ✅ descargados (`/*.pdf$` no aplica a `...pdf?h=…`, D-006) |

## Manifiesto

Cada ejecución escribe `manifiestos/<fecha-hora>.jsonl` (una línea por KID):

```json
{"fuente": "cobas", "url_ficha": "https://...", "url_pdf": "https://.../Clase+A/dfi-internacional.pdf",
 "isin_web": "ES0119199034", "clase_web": "Clase A", "fecha_descarga": "2026-11-30T13:31:39+00:00",
 "sha256": "fcc25b...", "tamano_bytes": 550483, "clave": "kid/cobas/fcc25b....pdf", "estado": "nuevo"}
```

`estado` ∈ `nuevo` · `ya_existia` · `bloqueado_robots` · `no_es_pdf` · `error`.

## Organización en S3

```
s3://<bucket>/kid/<fuente>/<sha256>.pdf      PDF; metadatos: fuente, url-pdf, url-ficha, isin-web, clase-web, fecha-descarga
s3://<bucket>/manifiestos/<fecha-hora>.jsonl
```

El nombre es la huella SHA-256 del contenido: el mismo PDF siempre tiene el mismo nombre → no se duplica.
Bucket **privado** (bloqueo de acceso público). Los datos solo salen por la API y la app.

## Scraping responsable

- ✅ `robots.txt` respetado (y comprobado con tests).
- ✅ User-Agent que identifica el proyecto (sin datos personales).
- ✅ 2 segundos entre peticiones, nunca en paralelo.
- ✅ Errores claros: si una web cambia y no hay enlaces, el resumen lo dice.
