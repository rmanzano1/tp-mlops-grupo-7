import pandas as pd
import pytest

from recommender import models


def ads(*rows):
    return pd.DataFrame(rows, columns=["advertiser_id", "product_id", "type", "date"])


def views(*rows):
    return pd.DataFrame(rows, columns=["advertiser_id", "product_id", "date"])


def as_list(df, adv):
    sub = df[df["advertiser_id"] == adv].sort_values("rank")
    return list(zip(sub["rank"], sub["product_id"], sub["score"]))




def test_filter_day_keeps_only_that_day_and_active_advertisers():
    df = views(
        ("A", "p1", "2026-11-15"),
        ("A", "p2", "2026-11-16"),  # otro día
        ("X", "p3", "2026-11-15"),  # advertiser inactivo
        ("B", "p4", "2026-11-15"),
    )
    out = models.filter_day(df, "2026-11-15", ["A", "B"])
    assert list(out["product_id"]) == ["p1", "p4"]




def test_top_product_counts_views_and_breaks_ties_by_product_id():
    df = views(
        ("A", "p2", "d"), ("A", "p2", "d"),
        ("A", "p3", "d"),
        ("A", "p1", "d"),
        ("B", "p9", "d"),
    )
    out = models.top_product(df)
    assert as_list(out, "A") == [(1, "p2", 2.0), (2, "p1", 1.0), (3, "p3", 1.0)]
    assert as_list(out, "B") == [(1, "p9", 1.0)]
    assert list(out.columns) == models.RESULT_COLUMNS


def test_top_product_keeps_at_most_n_per_advertiser():
    df = views(*[("A", f"p{i:02d}", "d") for i in range(30)])
    out = models.top_product(df, n=20)
    assert len(out) == 20
    assert list(out["rank"]) == list(range(1, 21))




def test_top_ctr_orders_by_ctr():
    df = ads(
        ("A", "p1", "impression", "d"), ("A", "p1", "impression", "d"), ("A", "p1", "click", "d"),
        ("A", "p2", "impression", "d"), ("A", "p2", "click", "d"),
        ("A", "p3", "impression", "d"),
    )
    out = models.top_ctr(df)
    assert as_list(out, "A") == [(1, "p2", 1.0), (2, "p1", 0.5), (3, "p3", 0.0)]


def test_top_ctr_click_without_impression_does_not_divide_by_zero():
    out = models.top_ctr(ads(("A", "p1", "click", "d")))
    assert as_list(out, "A") == [(1, "p1", 1.0)]


def test_top_ctr_ties_prefer_more_clicks_then_more_impressions_then_product_id():
    df = ads(
        # p1 y p2 tienen CTR 1.0, p2 tiene más clicks
        ("A", "p1", "click", "d"),
        ("A", "p2", "click", "d"), ("A", "p2", "click", "d"),
        # p3 y p4 tienen CTR 0, p4 tiene más impresiones; p5 empata con p3 en todo
        ("A", "p3", "impression", "d"),
        ("A", "p4", "impression", "d"), ("A", "p4", "impression", "d"),
        ("A", "p5", "impression", "d"),
    )
    out = models.top_ctr(df)
    assert [p for _, p, _ in as_list(out, "A")] == ["p2", "p1", "p4", "p3", "p5"]


def test_top_ctr_ranks_each_advertiser_separately():
    df = ads(("A", "p1", "impression", "d"), ("B", "p2", "impression", "d"))
    out = models.top_ctr(df)
    assert as_list(out, "A") == [(1, "p1", 0.0)]
    assert as_list(out, "B") == [(1, "p2", 0.0)]


@pytest.mark.parametrize("fn", [models.top_ctr, models.top_product])
def test_empty_input_returns_empty_result_with_columns(fn):
    empty = pd.DataFrame(columns=["advertiser_id", "product_id", "type", "date"])
    out = fn(empty)
    assert out.empty
    assert list(out.columns) == models.RESULT_COLUMNS
