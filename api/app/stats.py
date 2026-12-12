"""Estadísticas de /stats/, como funciones puras sobre filas de la tabla.

Cada fila es un dict con: date, advertiser_id, model, product_id.
"""

from collections import defaultdict
from statistics import mean


def jaccard(a: set, b: set) -> float:
    """Proporción de productos en común entre dos conjuntos (1 = iguales, 0 = disjuntos)."""
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def _sets(rows: list[dict]) -> dict:
    """{(date, advertiser_id, model): {product_id, ...}}"""
    out = defaultdict(set)
    for r in rows:
        out[(r["date"], r["advertiser_id"], r["model"])].add(r["product_id"])
    return out


def model_agreement(rows: list[dict], day) -> dict:
    """Cuánto coinciden TopCTR y TopProduct para cada advertiser en un día."""
    sets = _sets(r for r in rows if r["date"] == day)
    advertisers = sorted({adv for (_, adv, _) in sets})
    by_adv = []
    for adv in advertisers:
        ctr, prod = sets.get((day, adv, "top_ctr"), set()), sets.get((day, adv, "top_product"), set())
        by_adv.append(
            {"advertiser_id": adv, "shared_products": len(ctr & prod), "jaccard": round(jaccard(ctr, prod), 4)}
        )
    by_adv.sort(key=lambda x: (-x["jaccard"], x["advertiser_id"]))
    return {
        "date": day,
        "mean_jaccard": round(mean(x["jaccard"] for x in by_adv), 4) if by_adv else None,
        "by_advertiser": by_adv,
    }


def daily_variation(rows: list[dict], top: int = 5) -> list[dict]:
    """Advertisers cuyas recomendaciones más cambian de un día al siguiente.

    Para cada advertiser y modelo, compara cada día con el anterior:
    cambio = 1 - jaccard (0 = mismas recomendaciones, 1 = todas distintas).
    Se promedia sobre los días y los dos modelos.
    """
    sets = _sets(rows)
    series = defaultdict(list)  # (adv, model) -> [(date, set)]
    for (day, adv, model), products in sets.items():
        series[(adv, model)].append((day, products))

    changes = defaultdict(list)  # adv -> [cambio, ...]
    for (adv, _), points in series.items():
        points.sort(key=lambda p: p[0])
        for (_, prev), (_, curr) in zip(points, points[1:]):
            changes[adv].append(1 - jaccard(prev, curr))

    ranking = [
        {"advertiser_id": adv, "mean_daily_change": round(mean(c), 4), "comparisons": len(c)}
        for adv, c in changes.items()
        if c
    ]
    ranking.sort(key=lambda x: (-x["mean_daily_change"], x["advertiser_id"]))
    return ranking[:top]
