import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import main  # noqa: E402
from repository import get_repository  # noqa: E402


class FakeRepository:
    """Misma interfaz que repository.Repository, sobre una lista de filas en memoria."""

    def __init__(self, rows):
        self.rows = rows  # dicts: date, advertiser_id, model, rank, product_id, score

    def latest_date(self, advertiser_id=None, model=None):
        days = [
            r["date"]
            for r in self.rows
            if (advertiser_id is None or r["advertiser_id"] == advertiser_id)
            and (model is None or r["model"] == model)
        ]
        return max(days, default=None)

    def recommendations(self, advertiser_id, model, day):
        sel = [r for r in self.rows if (r["advertiser_id"], r["model"], r["date"]) == (advertiser_id, model, day)]
        return [{k: r[k] for k in ("rank", "product_id", "score")} for r in sorted(sel, key=lambda r: r["rank"])]

    def history(self, advertiser_id, since, until):
        sel = [r for r in self.rows if r["advertiser_id"] == advertiser_id and since <= r["date"] <= until]
        sel.sort(key=lambda r: (r["date"], r["model"], r["rank"]))
        return [{k: r[k] for k in ("date", "model", "rank", "product_id")} for r in sel]

    def summary(self):
        days = {r["date"] for r in self.rows}
        return {
            "first_date": min(days, default=None),
            "latest_date": max(days, default=None),
            "days": len(days),
            "advertisers": len({r["advertiser_id"] for r in self.rows}),
            "rows": len(self.rows),
        }

    def rows_since(self, since):
        return [
            {k: r[k] for k in ("date", "advertiser_id", "model", "product_id")}
            for r in self.rows
            if r["date"] >= since
        ]


LATEST = date(2026, 11, 28)


def make_rows():
    """10 días para el advertiser ADV1 y solo el último día para ADV2."""
    rows = []
    for offset in range(10):
        day = LATEST - timedelta(days=offset)
        for model, products in [("top_ctr", ["a", "b", "c"]), ("top_product", ["c", "d", "e"])]:
            if offset % 2 and model == "top_product":
                products = ["x", "y", "z"]  # cambia día por medio
            for rank, p in enumerate(products, start=1):
                rows.append(dict(date=day, advertiser_id="ADV1", model=model, rank=rank, product_id=p, score=1.0 / rank))
    for rank, p in enumerate(["q", "r"], start=1):
        rows.append(dict(date=LATEST, advertiser_id="ADV2", model="top_ctr", rank=rank, product_id=p, score=0.5))
    return rows


@pytest.fixture
def client():
    repo = FakeRepository(make_rows())
    main.app.dependency_overrides[get_repository] = lambda: repo
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


@pytest.fixture
def empty_client():
    main.app.dependency_overrides[get_repository] = lambda: FakeRepository([])
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()
