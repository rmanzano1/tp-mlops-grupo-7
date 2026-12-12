"""Consultas a PostgreSQL con psycopg2 (lo pide el enunciado). Solo lectura."""

import os
from collections.abc import Iterator
from datetime import date, timedelta

import psycopg2
from psycopg2.extras import RealDictCursor


def connect():
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=5,
    )


class Repository:
    def __init__(self, conn):
        self.conn = conn

    def _all(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(r) for r in cur.fetchall()]

    def latest_date(self, advertiser_id: str | None = None, model: str | None = None) -> date | None:
        sql, params = "SELECT max(date) AS d FROM recommendations WHERE TRUE", []
        if advertiser_id is not None:
            sql += " AND advertiser_id = %s"
            params.append(advertiser_id)
        if model is not None:
            sql += " AND model = %s"
            params.append(model)
        return self._all(sql, tuple(params))[0]["d"]

    def recommendations(self, advertiser_id: str, model: str, day: date) -> list[dict]:
        return self._all(
            "SELECT rank, product_id, score FROM recommendations"
            " WHERE advertiser_id = %s AND model = %s AND date = %s ORDER BY rank",
            (advertiser_id, model, day),
        )

    def history(self, advertiser_id: str, since: date, until: date) -> list[dict]:
        return self._all(
            "SELECT date, model, rank, product_id FROM recommendations"
            " WHERE advertiser_id = %s AND date BETWEEN %s AND %s ORDER BY date, model, rank",
            (advertiser_id, since, until),
        )

    def summary(self) -> dict:
        return self._all(
            "SELECT min(date) AS first_date, max(date) AS latest_date,"
            " count(DISTINCT date) AS days, count(DISTINCT advertiser_id) AS advertisers,"
            " count(*) AS rows FROM recommendations"
        )[0]

    def rows_since(self, since: date) -> list[dict]:
        return self._all(
            "SELECT date, advertiser_id, model, product_id FROM recommendations WHERE date >= %s",
            (since,),
        )


def get_repository() -> Iterator[Repository]:
    """Dependencia de FastAPI: una conexión por request, que se cierra al terminar."""
    conn = connect()
    try:
        yield Repository(conn)
    finally:
        conn.close()


def window_start(latest: date, days: int) -> date:
    """Primer día de una ventana de `days` días que termina en `latest` (inclusive)."""
    return latest - timedelta(days=days - 1)
