-- Postgres corre esto una sola vez, la primera vez que arranca con el volumen vacío.
-- La base "recommendations" (POSTGRES_DB) la crea la imagen; acá sumamos la de
-- metadatos de Airflow, igual que en RDS: un mismo servidor con dos bases.
CREATE DATABASE airflow;
