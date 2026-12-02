"""
app.py — Cuadro de mando (dashboard) para explorar los KID de fondos.

Fase del pipeline: 6 (visualización). Se despliega como contenedor Docker en Amazon ECS
Express Mode. NO se conecta a la base de datos: pide los datos a la API (variable API_URL).

Probar en local:
    pip install -r app/requirements.txt
    set API_URL=https://<url-de-la-api>        (Windows)  ·  export API_URL=...  (macOS/Linux)
    streamlit run app/app.py

Qué es Streamlit: una librería que convierte un script de Python en una página web.
Cada vez que el usuario toca un filtro, Streamlit vuelve a ejecutar el script de arriba a
abajo con los nuevos valores. Por eso cacheamos (@st.cache_data) las llamadas a la API:
para no repetirlas en cada clic.
"""

import os

import altair as alt
import pandas as pd
import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(page_title="KIDs de fondos", page_icon="📊", layout="wide")


# ---------------------------------------------------------------------------
# 1) Obtener los datos de la API
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300)   # guarda la respuesta 5 minutos
def pedir(ruta: str):
    """Llama a la API y devuelve el JSON. Timeout largo: la base de datos puede estar 'despertando'."""
    respuesta = requests.get(f"{API_URL}{ruta}", timeout=60)
    respuesta.raise_for_status()
    return respuesta.json()


try:
    fondos = pd.DataFrame(pedir("/fondos")["fondos"])
    estadisticas = pedir("/estadisticas")
    documentos = pd.DataFrame(pedir("/documentos"))
except Exception as error:
    st.error("No se han podido cargar los datos de la API.")
    st.info("Si la base de datos estaba en pausa (se duerme sola para no gastar), tarda unos 30 segundos "
            "en despertar. Espera un momento y recarga la página.")
    st.caption(f"Detalle técnico: {error}")
    st.stop()

if fondos.empty:
    st.warning("La base de datos todavía no tiene KID cargados. Ejecuta el pipeline (captura → extracción → carga).")
    st.stop()


def nombre_corto_gestora(nombre_completo):
    """
    Devuelve un nombre corto y homogéneo para la gestora («Bestinver» en vez de «BESTINVER GESTION S.A., SGIIC»).

    Por qué: el modelo copia el nombre tal cual sale en cada KID, y cada gestora lo escribe a su manera
    (mayúsculas, «S.G.I.I.C.», etc.). Son nombres largos que se cortan en los filtros y en las leyendas.
    Solo cambiamos cómo se MUESTRA: en la base de datos sigue el nombre original del KID.

    Parámetros: nombre_completo (str o None) tal como viene de la API.
    Devuelve: el nombre corto, o el original si no es una gestora conocida.
    """
    if pd.isna(nombre_completo) or not nombre_completo:   # NaN cuenta como «verdadero»: se mira aparte
        return "¿?"
    for clave, corto in [("azvalor", "Azvalor"), ("bestinver", "Bestinver"), ("cobas", "Cobas")]:
        if clave in nombre_completo.lower():
            return corto
    return nombre_completo   # gestora nueva: la dejamos como venga


def texto_o(valor: object, alternativa: str) -> object:
    """
    Devuelve el valor, o el texto alternativo si está vacío.

    Por qué: pandas representa un hueco como NaN, que cuenta como «verdadero» y se vería como «nan».

    Parámetros: valor (dato de una celda) y alternativa (texto a mostrar si falta).
    Devuelve: el valor original, o la alternativa si es None, NaN o texto vacío.
    """
    if pd.isna(valor) or valor == "":
        return alternativa
    return valor


# Guardamos el nombre completo (para la ficha) y usamos el corto en el resto de la app
fondos["gestora_completa"] = fondos["gestora"]
fondos["gestora"] = fondos["gestora"].apply(nombre_corto_gestora)

# Etiqueta legible para cada clase: "Cobas Internacional FI · Clase A (ES0119199034)"
fondos["etiqueta"] = (fondos["nombre_producto"].fillna("¿?") + " · " + fondos["nombre_clase"].fillna("clase única")
                      + " (" + fondos["isin"] + ")")

# ---------------------------------------------------------------------------
# 2) Cabecera y cifras clave
# ---------------------------------------------------------------------------
st.title("📊 KIDs de fondos de inversión")
st.markdown(
    "Datos extraídos **automáticamente con IA** (Amazon Bedrock) de los *Documentos de Datos Fundamentales* "
    "que publican las gestoras en sus webs. Cada fila es una **clase** de un fondo (cada clase tiene su ISIN y su KID)."
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Clases de fondos", len(fondos))
c2.metric("Gestoras", fondos["gestora"].nunique())
c3.metric("PDF descargados", int(documentos["documentos"].sum()) if not documentos.empty else 0)
c4.metric("Marcados para revisar", int(estadisticas["totales"]["para_revisar"]))
st.caption("«Marcados para revisar» = KID en los que la validación automática detectó algo raro "
           "(un campo vacío, un valor fuera de rango o un ISIN distinto al de la web).")

# ---------------------------------------------------------------------------
# 3) Filtros (barra lateral)
# ---------------------------------------------------------------------------
st.sidebar.header("Filtros")
gestoras = sorted(fondos["gestora"].dropna().unique())
elegidas = st.sidebar.multiselect("Gestora", gestoras, default=gestoras)
rango_sri = st.sidebar.slider("Indicador de riesgo (SRI)", 1, 7, (1, 7),
                              help="1 = riesgo más bajo, 7 = riesgo más alto")
filtrados = fondos[fondos["gestora"].isin(elegidas) & fondos["sri"].between(*rango_sri)]
st.sidebar.caption(f"{len(filtrados)} de {len(fondos)} clases seleccionadas")

pestana_tabla, pestana_graficos, pestana_ficha, pestana_como = st.tabs(
    ["📋 Tabla", "📈 Gráficos e interpretación", "🔎 Ficha de un fondo", "⚙️ Cómo funciona"])

# ---------------------------------------------------------------------------
# 4) Tabla
# ---------------------------------------------------------------------------
with pestana_tabla:
    # Copia solo para mostrar: un vacío (null) se vería como «None», que es jerga de Python.
    # Lo mostramos como «—», igual que en la ficha. Los datos originales no se tocan.
    tabla = filtrados.copy()
    tabla["nombre_clase"] = tabla["nombre_clase"].fillna("—")
    st.dataframe(
        tabla[["isin", "nombre_producto", "nombre_clase", "gestora", "sri", "periodo_mantenimiento_anios",
                   "gastos_corrientes_pct", "costes_entrada_pct", "costes_salida_pct", "fecha_documento",
                   "revisar", "url_pdf"]],
        hide_index=True,
        width="stretch",
        column_config={
            "isin": "ISIN",
            "nombre_producto": "Fondo",
            "nombre_clase": "Clase",
            "gestora": "Gestora",
            "sri": st.column_config.NumberColumn("SRI", help="Indicador resumido de riesgo, 1-7"),
            "periodo_mantenimiento_anios": st.column_config.NumberColumn("Mantener (años)"),
            "gastos_corrientes_pct": st.column_config.NumberColumn("Gastos corrientes %", format="%.2f"),
            "costes_entrada_pct": st.column_config.NumberColumn("Entrada %", format="%.2f"),
            "costes_salida_pct": st.column_config.NumberColumn("Salida %", format="%.2f"),
            "fecha_documento": "Fecha del KID",
            "revisar": st.column_config.CheckboxColumn("¿Revisar?"),
            "url_pdf": st.column_config.LinkColumn("PDF original", display_text="abrir"),
        },
    )
    st.caption("Los valores vacíos significan que el dato **no aparece** en el KID: el modelo tiene prohibido inventarlo.")

# ---------------------------------------------------------------------------
# 5) Gráficos, cada uno con su interpretación
# ---------------------------------------------------------------------------
with pestana_graficos:
    if filtrados.empty:
        st.info("No hay clases con los filtros elegidos.")
    else:
        # --- 5.1 Distribución del riesgo ---
        st.subheader("1. ¿Cuánto riesgo tienen los fondos?")
        conteo_sri = filtrados.groupby("sri").size().reset_index(name="clases")
        st.altair_chart(
            alt.Chart(conteo_sri).mark_bar().encode(
                x=alt.X("sri:O", title="SRI (1 = menos riesgo, 7 = más riesgo)"),
                y=alt.Y("clases:Q", title="Nº de clases"),
                tooltip=["sri", "clases"],
            ),
            width="stretch",
        )
        sri_mas_comun = int(conteo_sri.loc[conteo_sri["clases"].idxmax(), "sri"])
        pct_alto = (filtrados["sri"] >= 5).mean() * 100
        st.markdown(
            f"**Interpretación:** el nivel de riesgo más habitual es **{sri_mas_comun}**. "
            f"El {pct_alto:.0f} % de las clases tiene un SRI de 5 o más (riesgo alto). "
            "Tiene sentido: las gestoras analizadas son sobre todo de **renta variable** (acciones), que oscila más "
            "que la renta fija. Un SRI alto no significa «mal fondo», sino que su valor puede subir y bajar mucho."
        )

        # --- 5.2 Gastos por gestora ---
        st.subheader("2. ¿Cuánto cuesta cada año tener el fondo?")
        gastos = filtrados.dropna(subset=["gastos_corrientes_pct"])
        st.altair_chart(
            alt.Chart(gastos).mark_bar().encode(
                x=alt.X("gastos_corrientes_pct:Q", title="Gastos corrientes (% anual)"),
                y=alt.Y("etiqueta:N", sort="-x", title=None),
                color=alt.Color("gestora:N", title="Gestora"),
                tooltip=["etiqueta", "gastos_corrientes_pct"],
            ).properties(height=max(250, 22 * len(gastos))),
            width="stretch",
        )
        if not gastos.empty:
            barato = gastos.loc[gastos["gastos_corrientes_pct"].idxmin()]
            caro = gastos.loc[gastos["gastos_corrientes_pct"].idxmax()]
            st.markdown(
                f"**Interpretación:** los gastos van del **{barato['gastos_corrientes_pct']:.2f} %** "
                f"({barato['etiqueta']}) al **{caro['gastos_corrientes_pct']:.2f} %** ({caro['etiqueta']}). "
                f"Con 10.000 € invertidos, esa diferencia son unos "
                f"**{(caro['gastos_corrientes_pct'] - barato['gastos_corrientes_pct']) * 100:.0f} € al año**. "
                "Las distintas **clases de un mismo fondo** invierten en lo mismo: lo que cambia es el coste "
                "(y normalmente a quién va dirigida o la inversión mínima)."
            )

        # --- 5.3 Riesgo frente a gastos ---
        st.subheader("3. ¿Los fondos con más riesgo son más caros?")
        st.altair_chart(
            alt.Chart(gastos).mark_circle(size=120).encode(
                x=alt.X("sri:Q", title="SRI", scale=alt.Scale(domain=[1, 7])),
                y=alt.Y("gastos_corrientes_pct:Q", title="Gastos corrientes (% anual)"),
                color=alt.Color("gestora:N", title="Gestora"),
                tooltip=["etiqueta", "sri", "gastos_corrientes_pct"],
            ),
            width="stretch",
        )
        if len(gastos) >= 3 and gastos["sri"].nunique() > 1:
            correlacion = gastos["sri"].corr(gastos["gastos_corrientes_pct"])
            if correlacion > 0.3:
                lectura = "sí se aprecia que, **en general, a más riesgo más gastos**"
            elif correlacion < -0.3:
                lectura = "curiosamente, **a más riesgo, menos gastos**"
            else:
                lectura = "**no hay una relación clara** entre riesgo y gastos"
            st.markdown(
                f"**Interpretación:** la correlación es **{correlacion:.2f}** (va de -1 a 1; cerca de 0 = sin relación). "
                f"Es decir, {lectura}. ⚠️ Con solo {len(gastos)} clases de {gastos['gestora'].nunique()} gestoras "
                "**no se puede generalizar** al mercado: es una foto de nuestra muestra."
            )

        # --- 5.4 Calidad de la extracción ---
        st.subheader("4. ¿Cuánto nos podemos fiar de la extracción?")
        campos = ["isin", "nombre_producto", "gestora", "fecha_documento", "sri", "periodo_mantenimiento_anios",
                  "gastos_corrientes_pct", "costes_entrada_pct", "costes_salida_pct", "nombre_clase"]
        completitud = (filtrados[campos].notna().mean() * 100).round(0).reset_index()
        completitud.columns = ["campo", "porcentaje_relleno"]
        st.altair_chart(
            alt.Chart(completitud).mark_bar().encode(
                x=alt.X("porcentaje_relleno:Q", title="% de KID con el campo relleno", scale=alt.Scale(domain=[0, 100])),
                y=alt.Y("campo:N", sort="-x", title=None),
                tooltip=["campo", "porcentaje_relleno"],
            ),
            width="stretch",
        )
        st.markdown(
            "**Interpretación:** un campo al 100 % significa que el modelo lo encontró en todos los KID. "
            "Un campo por debajo no es necesariamente un error: puede que **ese dato no aparezca** en algunos "
            "documentos (por ejemplo, la clase en fondos que solo tienen una). La precisión real (si el valor es "
            "*correcto*) se mide comparando con una revisión manual: ver `docs/resultados.md`."
        )

# ---------------------------------------------------------------------------
# 6) Ficha de un fondo
# ---------------------------------------------------------------------------
with pestana_ficha:
    eleccion = st.selectbox("Elige una clase", fondos.sort_values("etiqueta")["etiqueta"])
    fila = fondos[fondos["etiqueta"] == eleccion].iloc[0]

    st.subheader(f"{texto_o(fila['nombre_producto'], '¿?')} — {texto_o(fila['nombre_clase'], 'clase única')}")
    st.write(f"**ISIN:** {fila['isin']} · **Gestora:** {texto_o(fila['gestora_completa'], '—')} · "
             f"**Fecha del KID:** {texto_o(fila['fecha_documento'], '—')}")

    def mostrar(valor, sufijo=""):
        """Muestra un número o '—' si no aparece en el KID."""
        return "—" if pd.isna(valor) else f"{valor:g}{sufijo}"

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Riesgo (SRI)", mostrar(fila["sri"], " / 7"))
    m2.metric("Mantener", mostrar(fila["periodo_mantenimiento_anios"], " años"))
    m3.metric("Gastos corrientes", mostrar(fila["gastos_corrientes_pct"], " %"))
    m4.metric("Coste de entrada", mostrar(fila["costes_entrada_pct"], " %"))
    m5.metric("Coste de salida", mostrar(fila["costes_salida_pct"], " %"))

    # --- De dónde sale cada dato (evidencias) ---
    # Pedimos el detalle del fondo a la API: trae, para cada campo, la frase del PDF que lo respalda.
    st.markdown("**¿De dónde sale cada dato?** El modelo cita la frase del PDF y el programa comprueba que existe.")
    try:
        evidencias = pedir(f"/fondos/{fila['isin']}").get("evidencias") or {}
    except Exception:
        evidencias = {}
    if evidencias:
        tabla_evidencias = pd.DataFrame([
            {
                "Campo": campo,
                "Frase del PDF": datos_evidencia.get("texto") or "—",
                # True = la frase está en el PDF · False = no aparece (revisar) · None = el campo está vacío
                "¿Está en el PDF?": {True: "✅ sí", False: "⚠️ no", None: "— (campo vacío)"}[datos_evidencia.get("encontrada")],
            }
            for campo, datos_evidencia in evidencias.items()
        ])
        st.dataframe(tabla_evidencias, hide_index=True, width="stretch")
        no_encontradas = (tabla_evidencias["¿Está en el PDF?"] == "⚠️ no").sum()
        st.caption("Interpretación: si todas las frases están en el PDF, es muy difícil que el modelo se haya "
                   "inventado un dato. " + (f"Aquí hay {no_encontradas} sin respaldo: conviene mirarlas en el PDF."
                                           if no_encontradas else "Aquí todas tienen respaldo."))
    else:
        st.caption("Este KID no tiene evidencias guardadas (se extrajo antes de añadirlas).")

    if fila["revisar"]:
        st.warning(f"La validación automática marcó este KID para revisar: {fila['avisos']}")
    else:
        st.success("La validación automática no detectó problemas en este KID.")
    st.markdown(f"[📄 Abrir el PDF original en la web de la gestora]({fila['url_pdf']})")
    st.caption(f"Descargado el {fila['fecha_descarga']} · extraído con {fila['modelo_bedrock']}")

# ---------------------------------------------------------------------------
# 7) Cómo funciona
# ---------------------------------------------------------------------------
with pestana_como:
    st.markdown("""
**El recorrido de un KID:**

1. **Captura** — un *scraper* en Python visita las webs de las gestoras, encuentra los PDF de los KID y los
   descarga respetando `robots.txt`, con pausas entre peticiones y sin descargar dos veces el mismo PDF.
2. **Almacenamiento** — los PDF se guardan en un bucket privado de **Amazon S3**, con su origen y fecha.
3. **Extracción con IA** — cada PDF se envía a un modelo de **Amazon Bedrock** con *salida estructurada*:
   el modelo está obligado a responder con exactamente los campos y tipos de nuestro esquema. Además cita la
   frase del PDF de donde sale cada dato (la «evidencia»), y el programa comprueba que esa frase existe.
4. **Base de datos** — los datos se cargan en **PostgreSQL** (Aurora Serverless) sin duplicados.
5. **API** — una función **Lambda** con FastAPI sirve los datos (esta app los pide ahí).
6. **Esta app** — Streamlit en **Amazon ECS**.

Toda la infraestructura se crea con **Terraform** desde **GitHub Actions**.
""")
    st.caption(f"API: {API_URL}/docs")
