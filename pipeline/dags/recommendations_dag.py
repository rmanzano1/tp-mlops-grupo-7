"""DAG nocturno de recomendaciones. Cada corrida procesa el día anterior (ver README)."""

from datetime import datetime, timedelta

from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import DAG

from recommender import jobs
from recommender.storage import S3Storage

PROCESS_DATE = "{{ macros.ds_add(ds, -1) }}"


def _run(job_name: str, date: str) -> dict:
    """Ejecuta un job de recommender/jobs.py contra S3 (las credenciales salen del entorno)."""
    job = getattr(jobs, job_name)
    return job(date, S3Storage.from_env())


with DAG(
    dag_id="recommendations",
    description="Pipeline nocturno: TopCTR y TopProduct por advertiser",
    schedule="0 0 * * *",
    start_date=datetime(2026, 11, 16),
    end_date=datetime(2026, 12, 20),
    catchup=True,
    max_active_runs=3,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=1),
        "execution_timeout": timedelta(minutes=10),
    },
    tags=["tp-mlops"],
) as dag:
    filtrar_datos = PythonOperator(
        task_id="FiltrarDatos",
        python_callable=_run,
        op_kwargs={"job_name": "filtrar_datos", "date": PROCESS_DATE},
    )
    top_ctr = PythonOperator(
        task_id="TopCTR",
        python_callable=_run,
        op_kwargs={"job_name": "top_ctr", "date": PROCESS_DATE},
    )
    top_product = PythonOperator(
        task_id="TopProduct",
        python_callable=_run,
        op_kwargs={"job_name": "top_product", "date": PROCESS_DATE},
    )
    db_writing = PythonOperator(
        task_id="DBWriting",
        python_callable=_run,
        op_kwargs={"job_name": "db_writing", "date": PROCESS_DATE},
    )

    filtrar_datos >> [top_ctr, top_product] >> db_writing
