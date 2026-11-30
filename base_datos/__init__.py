"""
Paquete `base_datos` — Fase 4 del pipeline: PostgreSQL (Aurora Serverless v2) vía RDS Data API.

Módulos:
    db.py            -> pequeña "capa" para lanzar SQL con la Data API (la usan el cargador y la API)
    schema.sql       -> las tablas y la vista
    crear_tablas.py  -> ejecuta schema.sql
    cargar.py        -> lee las extracciones de S3 y las inserta sin duplicados ("upsert")
"""
