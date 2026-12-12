import sys
from pathlib import Path

# `recommender` vive en la carpeta de DAGs, como en Airflow.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dags"))
