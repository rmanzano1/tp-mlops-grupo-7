"""Acceso a PostgreSQL con psycopg2."""

import os
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
MODELS = ("top_ctr", "top_product")


def connect():
    """Abre una conexión con los datos de las variables de entorno DB_*."""
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=10,
    )


def ensure_schema(conn) -> None:
    """Crea la tabla si no existe. Es seguro correrlo muchas veces."""
    with conn, conn.cursor() as cur:
        cur.execute(SCHEMA_PATH.read_text())


def write_recommendations(conn, date: str, model: str, df: pd.DataFrame) -> int:
    """Reemplaza las recomendaciones de (date, model); idempotente, borra e inserta en una transacción."""
    if model not in MODELS:
        raise ValueError(f"Modelo desconocido: {model!r}")

    rows = [
        (date, r.advertiser_id, model, int(r.rank), r.product_id, float(r.score))
        for r in df.itertuples(index=False)
    ]
    with conn, conn.cursor() as cur:  # commit al salir del bloque; rollback si hay error
        cur.execute("DELETE FROM recommendations WHERE date = %s AND model = %s", (date, model))
        if rows:
            execute_values(
                cur,
                "INSERT INTO recommendations (date, advertiser_id, model, rank, product_id, score)"
                " VALUES %s",
                rows,
            )
    return len(rows)
