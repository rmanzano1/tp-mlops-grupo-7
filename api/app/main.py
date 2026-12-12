"""API de recomendaciones del TP.

Endpoints que pide el enunciado:
    GET /recommendations/{adv}/{modelo}   recomendaciones del día
    GET /stats/                           estadísticas
    GET /history/{adv}/                   recomendaciones de los últimos 7 días

"Del día" y "últimos 7 días" se cuentan desde la fecha más reciente que hay en
la base, no desde la fecha del reloj: si el pipeline de anoche todavía no
corrió, la API sigue respondiendo con lo último disponible.
"""

from datetime import date

import psycopg2
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

import stats
from repository import Repository, get_repository, window_start

HISTORY_DAYS = 7

# Nombre en la URL (sin importar mayúsculas) -> nombre en la base
MODEL_ALIASES = {
    "topctr": "top_ctr",
    "top_ctr": "top_ctr",
    "topproduct": "top_product",
    "top_product": "top_product",
}
MODEL_NAMES = {"top_ctr": "TopCTR", "top_product": "TopProduct"}

app = FastAPI(
    title="TP MLOps: recomendaciones AdTech",
    description="Sirve las recomendaciones que calcula todas las noches el pipeline de Airflow.",
    version="1.0.0",
)


@app.exception_handler(psycopg2.OperationalError)
def database_unavailable(_: Request, exc: psycopg2.OperationalError):
    # Error de la base: se responde 503, no es un error del cliente.
    return JSONResponse(status_code=503, content={"detail": "La base de datos no está disponible"})


def resolve_model(modelo: str) -> str:
    model = MODEL_ALIASES.get(modelo.lower())
    if model is None:
        options = ", ".join(MODEL_NAMES.values())
        raise HTTPException(404, detail=f"Modelo desconocido '{modelo}'. Opciones: {options}")
    return model


@app.get("/")
def root():
    return {
        "service": "recomendaciones AdTech",
        "endpoints": ["/recommendations/{adv}/{modelo}", "/stats/", "/history/{adv}/"],
        "models": list(MODEL_NAMES.values()),
        "docs": "/docs",
    }


@app.get("/health")
def health():
    """Para el health check del balanceador: responde si el proceso está vivo."""
    return {"status": "ok"}


@app.get("/recommendations/{adv}/{modelo}")
def recommendations(
    adv: str,
    modelo: str,
    day: date | None = None,
    repo: Repository = Depends(get_repository),
):
    """Recomendaciones de un advertiser con un modelo (TopCTR o TopProduct).

    Por defecto devuelve las del día más reciente; con `?day=YYYY-MM-DD` se pide otro día.
    """
    model = resolve_model(modelo)
    if day is None:
        day = repo.latest_date(adv, model)
        if day is None:
            raise HTTPException(404, detail=f"No hay recomendaciones para el advertiser '{adv}'")

    items = repo.recommendations(adv, model, day)
    if not items:
        raise HTTPException(404, detail=f"No hay recomendaciones de '{adv}' con {MODEL_NAMES[model]} para el {day}")
    return {"advertiser_id": adv, "model": MODEL_NAMES[model], "date": day, "recommendations": items}


@app.get("/history/{adv}/")
def history(adv: str, repo: Repository = Depends(get_repository)):
    """Todas las recomendaciones del advertiser en los últimos 7 días con datos."""
    latest = repo.latest_date(adv)
    if latest is None:
        raise HTTPException(404, detail=f"No hay recomendaciones para el advertiser '{adv}'")

    since = window_start(latest, HISTORY_DAYS)
    by_day: dict[date, dict[str, list[str]]] = {}
    for r in repo.history(adv, since, latest):
        day = by_day.setdefault(r["date"], {name: [] for name in MODEL_NAMES.values()})
        day[MODEL_NAMES[r["model"]]].append(r["product_id"])  # ya vienen ordenadas por puesto

    return {
        "advertiser_id": adv,
        "from": since,
        "to": latest,
        "days": [{"date": d, **models} for d, models in sorted(by_day.items(), reverse=True)],
    }


@app.get("/stats/")
def get_stats(repo: Repository = Depends(get_repository)):
    """Resumen de las recomendaciones guardadas."""
    summary = repo.summary()
    latest = summary["latest_date"]
    if latest is None:
        return {"message": "Todavía no hay recomendaciones: corré el pipeline", **summary}

    rows = repo.rows_since(window_start(latest, HISTORY_DAYS))
    return {
        **summary,
        "advertisers_latest_day": len({r["advertiser_id"] for r in rows if r["date"] == latest}),
        "model_agreement": stats.model_agreement(rows, latest),
        "most_variable_advertisers": {
            "window_days": HISTORY_DAYS,
            "ranking": stats.daily_variation(rows),
        },
    }
