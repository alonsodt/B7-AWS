# =============================================================
# Dockerfile — "Receta" para construir la imagen de la app Streamlit
# =============================================================
# Una imagen Docker es un paquete con el sistema operativo mínimo, Python, las librerías y
# nuestro código. ECS (el servicio de contenedores de AWS) la descarga de ECR y la ejecuta.
# La construye el workflow .github/workflows/desplegar.yml (no hace falta Docker en local).

# 1) Partimos de una imagen oficial con Python 3.12 ("slim" = versión reducida, pesa menos)
FROM python:3.12-slim

# 2) Carpeta de trabajo dentro del contenedor
WORKDIR /app

# 3) Instalamos las dependencias ANTES de copiar el código: Docker guarda cada paso en caché,
#    y así, si solo cambia app.py, no reinstala las librerías (construcciones más rápidas).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4) Copiamos el código
COPY app.py .

# 5) No ejecutamos como "root" (administrador) por seguridad: creamos un usuario normal
RUN useradd --create-home streamlit
USER streamlit

# 6) Streamlit escucha en el puerto 8501
EXPOSE 8501

# 7) Comando de arranque. headless = sin abrir navegador; 0.0.0.0 = aceptar conexiones de fuera del contenedor
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", "--browser.gatherUsageStats=false"]
