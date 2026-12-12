"""Corre las tareas del pipeline sobre los datos reales, con una carpeta local en vez de S3.

Necesita los datos generados (python scripts/generate_data.py); si no están, se saltea.
"""

import shutil
from pathlib import Path

import pytest

from recommender import jobs
from recommender import storage as st
from recommender.storage import LocalStorage

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
DATE = "2026-11-15"

pytestmark = pytest.mark.skipif(not (RAW / "ads_views").exists(), reason="faltan los datos en data/raw")


@pytest.fixture
def storage(tmp_path):
    shutil.copytree(RAW, tmp_path / "raw")
    return LocalStorage(tmp_path)


def test_pipeline_one_day(storage):
    summary = jobs.filtrar_datos(DATE, storage)
    assert summary["product_views"] > 0 and summary["ads_views"] > 0

    active = set(storage.read_csv(st.RAW_ADVERTISERS)["advertiser_id"])
    filtered = storage.read_csv(st.filtered_ads_views_key(DATE))
    assert set(filtered["advertiser_id"]) <= active
    assert set(filtered["date"]) == {DATE}

    for job, model in [(jobs.top_ctr, "top_ctr"), (jobs.top_product, "top_product")]:
        job(DATE, storage)
        result = storage.read_csv(st.result_key(DATE, model)).astype({"rank": int, "score": float})
        per_adv = result.groupby("advertiser_id")["rank"]
        assert set(result["advertiser_id"]) <= active
        assert per_adv.max().max() <= 20
        # los puestos de cada advertiser son 1..k, sin huecos
        assert all(list(r) == list(range(1, len(r) + 1)) for _, r in per_adv)
        # dentro de cada advertiser, el puntaje no sube al bajar en el ranking
        assert all(
            g.sort_values("rank")["score"].is_monotonic_decreasing
            for _, g in result.groupby("advertiser_id")
        )
