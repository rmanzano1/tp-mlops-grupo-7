"""Una función por tarea del DAG. Las tareas no usan XCom: leen y escriben en S3 según la fecha."""

from recommender import db, models
from recommender import storage as st


def filtrar_datos(date: str, storage: st.Storage) -> dict:
    """FiltrarDatos: logs del día, solo de advertisers activos."""
    active = storage.read_csv(st.RAW_ADVERTISERS)["advertiser_id"]

    product_views = models.filter_day(storage.read_csv(st.RAW_PRODUCT_VIEWS), date, active)
    ads_views = models.filter_day(storage.read_csv(st.RAW_ADS_VIEWS), date, active)

    storage.write_csv(product_views, st.filtered_product_views_key(date))
    storage.write_csv(ads_views, st.filtered_ads_views_key(date))
    return {"date": date, "product_views": len(product_views), "ads_views": len(ads_views)}


def top_ctr(date: str, storage: st.Storage) -> dict:
    ads_views = storage.read_csv(st.filtered_ads_views_key(date))
    result = models.top_ctr(ads_views)
    storage.write_csv(result, st.result_key(date, "top_ctr"))
    return {"date": date, "rows": len(result), "advertisers": int(result["advertiser_id"].nunique())}


def top_product(date: str, storage: st.Storage) -> dict:
    product_views = storage.read_csv(st.filtered_product_views_key(date))
    result = models.top_product(product_views)
    storage.write_csv(result, st.result_key(date, "top_product"))
    return {"date": date, "rows": len(result), "advertisers": int(result["advertiser_id"].nunique())}


def db_writing(date: str, storage: st.Storage, connect=db.connect) -> dict:
    """DBWriting: vuelca los resultados de los dos modelos en PostgreSQL."""
    written = {}
    conn = connect()
    try:
        db.ensure_schema(conn)
        for model in db.MODELS:
            df = storage.read_csv(st.result_key(date, model))
            if not df.empty:
                df = df.astype({"rank": int, "score": float})
            written[model] = db.write_recommendations(conn, date, model, df)
    finally:
        conn.close()
    return {"date": date, **written}
