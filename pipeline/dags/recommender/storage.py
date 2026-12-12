"""Lectura y escritura de CSV en S3, o en una carpeta local para tests. Credenciales desde el entorno."""

import io
import os
from pathlib import Path
from typing import Protocol

import pandas as pd

# Claves (rutas) de los archivos dentro del bucket
RAW_ADVERTISERS = "raw/advertiser_ids"
RAW_PRODUCT_VIEWS = "raw/product_views"
RAW_ADS_VIEWS = "raw/ads_views"


def filtered_product_views_key(date: str) -> str:
    return f"intermediate/{date}/product_views.csv"


def filtered_ads_views_key(date: str) -> str:
    return f"intermediate/{date}/ads_views.csv"


def result_key(date: str, model: str) -> str:
    return f"results/{date}/{model}.csv"


class Storage(Protocol):
    def read_csv(self, key: str) -> pd.DataFrame: ...

    def write_csv(self, df: pd.DataFrame, key: str) -> None: ...


class S3Storage:
    def __init__(self, bucket: str, client=None):
        if client is None:
            import boto3

            client = boto3.client("s3", endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None)
        self.bucket = bucket
        self.client = client

    @classmethod
    def from_env(cls) -> "S3Storage":
        bucket = os.environ.get("S3_BUCKET")
        if not bucket:
            raise RuntimeError("Falta la variable de entorno S3_BUCKET")
        return cls(bucket)

    def read_csv(self, key: str) -> pd.DataFrame:
        obj = self.client.get_object(Bucket=self.bucket, Key=key)
        return pd.read_csv(io.BytesIO(obj["Body"].read()), dtype=str)

    def write_csv(self, df: pd.DataFrame, key: str) -> None:
        body = df.to_csv(index=False).encode("utf-8")
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body, ContentType="text/csv")


class LocalStorage:
    """Misma interfaz que S3Storage, sobre una carpeta. Útil para tests y pruebas rápidas."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def read_csv(self, key: str) -> pd.DataFrame:
        return pd.read_csv(self.root / key, dtype=str)

    def write_csv(self, df: pd.DataFrame, key: str) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
