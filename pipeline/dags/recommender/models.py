"""Modelos de recomendación como funciones puras sobre DataFrames."""

from collections.abc import Iterable

import pandas as pd

TOP_N = 20
RESULT_COLUMNS = ["advertiser_id", "rank", "product_id", "score"]


def filter_day(df: pd.DataFrame, date: str, active_advertisers: Iterable[str]) -> pd.DataFrame:
    """FiltrarDatos: deja solo los eventos del día `date` de advertisers activos."""
    mask = (df["date"] == date) & df["advertiser_id"].isin(set(active_advertisers))
    return df.loc[mask].reset_index(drop=True)


def _rank_top_n(df: pd.DataFrame, sort_by: list[str], ascending: list[bool], n: int) -> pd.DataFrame:
    """Ordena dentro de cada advertiser, se queda con los n primeros y numera el puesto."""
    ordered = df.sort_values(["advertiser_id", *sort_by], ascending=[True, *ascending], kind="mergesort")
    top = ordered.groupby("advertiser_id", sort=False).head(n).copy()
    top["rank"] = top.groupby("advertiser_id", sort=False).cumcount() + 1
    return top


def top_product(product_views: pd.DataFrame, n: int = TOP_N) -> pd.DataFrame:
    """TopProduct: los n productos más vistos de cada advertiser; empates por product_id."""
    if product_views.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)

    counts = (
        product_views.groupby(["advertiser_id", "product_id"]).size().rename("views").reset_index()
    )
    top = _rank_top_n(counts, ["views", "product_id"], [False, True], n)
    top["score"] = top["views"].astype(float)
    return top[RESULT_COLUMNS].reset_index(drop=True)


def top_ctr(ads_views: pd.DataFrame, n: int = TOP_N) -> pd.DataFrame:
    """TopCTR: los n productos con mejor CTR; el denominador es max(impresiones, clicks) (ver README)."""
    if ads_views.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)

    counts = (
        ads_views.pivot_table(
            index=["advertiser_id", "product_id"], columns="type", aggfunc="size", fill_value=0
        )
        .reindex(columns=["impression", "click"], fill_value=0)
        .rename(columns={"impression": "impressions", "click": "clicks"})
        .reset_index()
    )
    counts.columns.name = None
    denominator = counts[["impressions", "clicks"]].max(axis=1)
    counts["ctr"] = counts["clicks"] / denominator

    top = _rank_top_n(
        counts, ["ctr", "clicks", "impressions", "product_id"], [False, False, False, True], n
    )
    top["score"] = top["ctr"].astype(float)
    return top[RESULT_COLUMNS].reset_index(drop=True)
