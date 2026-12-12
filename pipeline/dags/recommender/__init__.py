"""Lógica del pipeline de recomendaciones (independiente de Airflow).

- models.py:  cálculos puros con pandas (sin S3 ni base de datos), fáciles de testear.
- storage.py: lectura y escritura de CSV en S3 (o en una carpeta local).
- db.py:      esquema y escritura en PostgreSQL con psycopg2.
- jobs.py:    una función por tarea del DAG; une las tres piezas anteriores.
"""
