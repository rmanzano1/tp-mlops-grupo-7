import psycopg2
import pytest
from fastapi.testclient import TestClient

import main
from repository import get_repository
from conftest import LATEST


def test_root_and_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}




def test_recommendations_returns_latest_day_ordered_by_rank(client):
    r = client.get("/recommendations/ADV1/TopCTR")
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == LATEST.isoformat()
    assert body["model"] == "TopCTR"
    assert [x["product_id"] for x in body["recommendations"]] == ["a", "b", "c"]
    assert [x["rank"] for x in body["recommendations"]] == [1, 2, 3]


@pytest.mark.parametrize("name", ["TopProduct", "topproduct", "top_product", "TOPPRODUCT"])
def test_model_name_is_case_insensitive(client, name):
    assert client.get(f"/recommendations/ADV1/{name}").json()["model"] == "TopProduct"


def test_specific_day(client):
    r = client.get("/recommendations/ADV1/TopProduct", params={"day": "2026-11-27"})
    assert [x["product_id"] for x in r.json()["recommendations"]] == ["x", "y", "z"]


def test_unknown_model_is_404_with_options(client):
    r = client.get("/recommendations/ADV1/Random")
    assert r.status_code == 404
    assert "TopCTR" in r.json()["detail"] and "TopProduct" in r.json()["detail"]


def test_unknown_advertiser_is_404(client):
    assert client.get("/recommendations/NOPE/TopCTR").status_code == 404


def test_day_without_data_is_404(client):
    assert client.get("/recommendations/ADV1/TopCTR", params={"day": "2020-01-01"}).status_code == 404


def test_invalid_day_is_422(client):
    assert client.get("/recommendations/ADV1/TopCTR", params={"day": "ayer"}).status_code == 422




def test_history_covers_last_7_days_newest_first(client):
    body = client.get("/history/ADV1/").json()
    assert body["to"] == "2026-11-28" and body["from"] == "2026-11-22"
    assert [d["date"] for d in body["days"]] == [f"2026-11-{d}" for d in range(28, 21, -1)]
    assert body["days"][0]["TopCTR"] == ["a", "b", "c"]
    assert body["days"][1]["TopProduct"] == ["x", "y", "z"]


def test_history_unknown_advertiser_is_404(client):
    assert client.get("/history/NOPE/").status_code == 404




def test_stats(client):
    body = client.get("/stats/").json()
    assert body["latest_date"] == "2026-11-28"
    assert body["advertisers_latest_day"] == 2
    agreement = {x["advertiser_id"]: x for x in body["model_agreement"]["by_advertiser"]}
    assert agreement["ADV1"]["shared_products"] == 1  # "c" está en los dos modelos
    ranking = body["most_variable_advertisers"]["ranking"]
    assert ranking[0]["advertiser_id"] == "ADV1" and ranking[0]["mean_daily_change"] > 0


def test_stats_without_data(empty_client):
    body = empty_client.get("/stats/").json()
    assert body["rows"] == 0 and "message" in body




def test_database_down_is_503():
    def broken():
        raise psycopg2.OperationalError("connection refused")

    main.app.dependency_overrides[get_repository] = broken
    try:
        r = TestClient(main.app).get("/stats/")
    finally:
        main.app.dependency_overrides.clear()
    assert r.status_code == 503
