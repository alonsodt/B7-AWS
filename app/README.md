# app/ — Fase 6: Aplicación web (dashboard)

**Qué hace:** web para explorar los fondos. **Lee los datos de la API** (variable `API_URL`), no de la base de datos:
no tiene ningún permiso sobre AWS.

**Cómo está montada:** Streamlit en un contenedor Docker ([`Dockerfile`](Dockerfile)) desplegado en **Amazon ECS
Express Mode**, que da una URL HTTPS pública. La imagen la construye y sube a ECR el workflow `desplegar.yml`.

## Pantallas

1. **Cifras clave**: nº de clases, gestoras, PDF descargados y KID marcados para revisar.
2. **📋 Tabla** con filtros (gestora, rango de SRI) y enlace al PDF original.
3. **📈 Gráficos e interpretación** — cada gráfico lleva una interpretación **calculada con los datos reales**:
   - ¿Cuánto riesgo tienen los fondos? (SRI más habitual, % de riesgo alto)
   - ¿Cuánto cuesta cada año tener el fondo? (más barato vs. más caro, diferencia en € sobre 10.000 €)
   - ¿Los fondos con más riesgo son más caros? (correlación explicada y advertencia de muestra pequeña)
   - ¿Cuánto nos podemos fiar de la extracción? (% de KID con cada campo relleno)
4. **🔎 Ficha de un fondo**: todos los campos, avisos de validación y enlace al PDF.
5. **⚙️ Cómo funciona**: el recorrido de un KID explicado.

## Probar en local

```bash
pip install -r app/requirements.txt
set API_URL=https://<url-de-la-api>     # Windows (macOS/Linux: export API_URL=...)
streamlit run app/app.py
```

Si la API tarda (la base de datos estaba pausada), la app muestra un mensaje pidiendo recargar en 30 s.
