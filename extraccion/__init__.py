"""
Paquete `extraccion` — Fase 3 del pipeline: extracción de datos de los KID con Amazon Bedrock.

Módulos:
    esquema_kid.py -> el esquema JSON del Anexo A (fuente de verdad de los campos) + validación
    extraer.py     -> envía cada PDF a Bedrock y guarda el resultado en S3 (extracciones/)
    evaluar.py     -> compara lo extraído con una revisión manual y calcula la precisión
"""
