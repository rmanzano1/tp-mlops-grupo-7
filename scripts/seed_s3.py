"""Crea el bucket y sube los datos crudos a S3; si faltan, los genera antes."""

import argparse
import os
import tempfile
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError

from generate_data import generate

FILES = ["advertiser_ids", "product_views", "ads_views"]


def wait_for_s3(client, attempts: int = 30) -> None:
    for i in range(attempts):
        try:
            client.list_buckets()
            return
        except EndpointConnectionError:
            print(f"Esperando a S3... ({i + 1}/{attempts})")
            time.sleep(2)
    raise SystemExit("S3 no respondió a tiempo")


def ensure_bucket(client, bucket: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        client.create_bucket(Bucket=bucket)
        print(f"Bucket creado: {bucket}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src", type=Path, default=Path("data/raw"))
    args = parser.parse_args()

    bucket = os.environ["S3_BUCKET"]
    client = boto3.client("s3", endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None)
    wait_for_s3(client)
    ensure_bucket(client, bucket)

    with tempfile.TemporaryDirectory() as tmp:
        src = args.src
        if not all((src / f).exists() for f in FILES):
            src = Path(tmp)
            print(f"No están los datos en {args.src}: los genero")
            generate(src)
        for name in FILES:
            client.upload_file(str(src / name), bucket, f"raw/{name}")
            print(f"Subido s3://{bucket}/raw/{name}")


if __name__ == "__main__":
    main()
