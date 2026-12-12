# TP Final MLOps 2026: recomendaciones AdTech

Sistema de recomendación de productos para publicidad online. Un pipeline de
Airflow calcula todas las noches dos modelos (TopCTR y TopProduct) por
advertiser, los guarda en PostgreSQL y una API en FastAPI los sirve.

El sistema está pensado para correr en **AWS**: Airflow en EC2, los datos en S3,
PostgreSQL en RDS y la API en ECS Express Mode. El paso a paso del deploy está en
[docs/deploy-aws.md](docs/deploy-aws.md).

Para desarrollar y probar sin usar la nube, también se puede levantar completo en
local con Docker Compose, que simula cada servicio de AWS con un contenedor.

## Arquitectura

```
          local (docker compose)                 AWS (entrega)
┌──────────────────────────────────┐
│ s3       RustFS (S3 compatible)  │   →   S3
│ airflow  pipeline nocturno       │   →   EC2 (t2.small)
│ db       PostgreSQL 17           │   →   RDS PostgreSQL
│ api      FastAPI + uvicorn       │   →   ECS Express Mode
└──────────────────────────────────┘

S3 raw/ ──► FiltrarDatos ──┬──► TopCTR ─────┬──► DBWriting ──► PostgreSQL ──► API
            (intermediate/) └──► TopProduct ─┘   (results/)
```

El código es el mismo en local y en AWS: lo único que cambia son las variables
de entorno (`DB_HOST`, `S3_ENDPOINT_URL`, etc.).

## Estructura

```
tp-mlops/
├── docker-compose.yml        los 4 servicios + una tarea que carga los datos en S3
├── .env.example              variables de entorno (copiar a .env)
├── api/                      la API (la única imagen Docker propia)
│   ├── Dockerfile
│   ├── app/main.py           endpoints
│   ├── app/repository.py     consultas a Postgres con psycopg2
│   ├── app/stats.py          cálculos de /stats/ (funciones puras)
│   └── tests/
├── pipeline/
│   ├── dags/recommendations_dag.py   el DAG (FiltrarDatos → TopCTR/TopProduct → DBWriting)
│   ├── dags/recommender/             la lógica, sin Airflow: se puede testear sola
│   │   ├── models.py         TopCTR y TopProduct con pandas
│   │   ├── storage.py        lectura y escritura de CSV en S3
│   │   ├── db.py             escritura en Postgres con psycopg2
│   │   ├── jobs.py           una función por tarea del DAG
│   │   └── schema.sql        la tabla de recomendaciones
│   └── tests/
├── db/init/                  crea la base de metadatos de Airflow
├── scripts/
│   ├── generate_data.py      copia fiel del notebook de la cátedra
│   └── seed_s3.py            crea el bucket y sube los datos crudos
└── docs/
    └── deploy-aws.md         deploy en AWS, apagado y reencendido
```

## Desarrollo y pruebas locales

Requisitos: Docker con Compose. Unos 4 GB de RAM libres (Airflow usa ~1,7 GB).

```bash
cp .env.example .env          # y cambiar las contraseñas
docker compose up -d --build
```

Al arrancar:
1. `s3-init` crea el bucket y sube los datos crudos (los genera si no están en `data/raw/`).
2. Airflow arranca con el DAG prendido y, por `catchup=True`, procesa todos los
   días pendientes desde el 15/11 hasta ayer. Tarda menos de un minuto.
3. La API ya puede responder.

| Qué | Dónde |
|---|---|
| API (documentación interactiva) | http://localhost:8000/docs |
| Airflow (sin login en local) | http://localhost:8080 |
| Consola de S3 (usuario y clave: `S3_ACCESS_KEY` / `S3_SECRET_KEY` del `.env`) | http://localhost:9001/rustfs/console/ |
| PostgreSQL | `localhost:5432`, usuario y clave del `.env` |

### Probar la API

```bash
ADV=IDOFCO721HTJGDH7332G   # cualquier advertiser activo (ver data/raw/advertiser_ids)

curl localhost:8000/recommendations/$ADV/TopCTR
curl localhost:8000/recommendations/$ADV/TopProduct?day=2026-11-20
curl localhost:8000/history/$ADV/
curl localhost:8000/stats/
```

| Endpoint | Devuelve |
|---|---|
| `GET /recommendations/{adv}/{modelo}` | Recomendaciones del día más reciente (o del día `?day=YYYY-MM-DD`). El modelo acepta `TopCTR` o `TopProduct`, sin importar mayúsculas |
| `GET /history/{adv}/` | Las recomendaciones de los dos modelos en los últimos 7 días, del más nuevo al más viejo |
| `GET /stats/` | Rango de fechas, cantidad de advertisers y filas, coincidencia entre modelos y advertisers que más cambian día a día |
| `GET /health` | `{"status": "ok"}`, para el health check de ECS |

Errores: modelo o advertiser inexistente → 404; fecha mal escrita → 422; base caída → 503.

### Comandos útiles

```bash
docker compose ps                         # estado de los servicios
docker compose logs -f airflow            # logs de un servicio
docker compose exec db psql -U tp -d recommendations   # consola SQL

# Volver a correr un día (por ejemplo, después de cambiar un modelo)
docker compose exec airflow airflow tasks clear recommendations \
    --start-date 2026-11-21 --end-date 2026-11-21 --yes

docker compose down                       # apagar (los datos quedan en los volúmenes)
docker compose down -v                    # apagar y borrar todos los datos
```

## Tests

Corren sin Docker, con un venv propio del proyecto:

```bash
python3 -m venv .venv
.venv/bin/pip install pandas boto3 psycopg2-binary "fastapi[standard]" pytest httpx
.venv/bin/python scripts/generate_data.py      # para el test del pipeline con datos reales
.venv/bin/python -m pytest pipeline/tests api/tests
```

- `pipeline/tests`: los dos modelos con casos chicos armados a mano, y el pipeline
  completo de un día sobre los datos reales (con una carpeta local en vez de S3).
- `api/tests`: todos los endpoints con un repositorio falso en memoria (sin Postgres).

## Decisiones de diseño

Cosas que el enunciado no define y que decidimos nosotros.

**Qué día procesa cada corrida.** En Airflow 3, la corrida programada a las
00:00 del día D tiene fecha lógica D. A esa hora los logs completos son los de
D-1, así que cada corrida procesa D-1 (`macros.ds_add(ds, -1)`) y guarda las
recomendaciones con esa fecha. Por eso `start_date` es el 16/11: la primera
corrida procesa el 15/11, que es el primer día de datos.

**El esquema guarda la fecha y acumula días.** Una fila por (fecha, advertiser,
modelo, puesto). Sin la fecha no se podrían responder `/history` ni las
estadísticas de variación diaria. Ver [schema.sql](pipeline/dags/recommender/schema.sql).

**Las tareas son idempotentes.** DBWriting borra e inserta las filas de ese día
dentro de una misma transacción. Si una tarea se reintenta o se vuelve a correr
un día, el resultado es el mismo y no quedan duplicados.

**TopCTR y los casos borde.** En los datos hay, por advertiser y por día, unos
70 productos con eventos de anuncios pero en general **un solo producto con
clicks**. Además, 1 de cada 4 productos con clicks no tiene impresiones.
- CTR = clicks / max(impresiones, clicks): si hay clicks sin impresiones, un
  click implica que el anuncio se mostró. Así no se divide por cero y el CTR nunca pasa de 1.
- Entran todos los productos con eventos, aunque su CTR sea 0, para llegar a 20.
- Empates: más clicks, después más impresiones, después `product_id`.

  Consecuencia: casi todo el top 20 de TopCTR tiene CTR 0 y lo ordena el
  desempate. Una mejora posible es suavizar el CTR (por ejemplo, un promedio
  bayesiano).

**"Del día" y "últimos 7 días" se cuentan desde la última fecha en la base**, no
desde el reloj. Si el pipeline de anoche todavía no corrió, la API sigue
respondiendo con lo último disponible.

**Sin XCom entre tareas.** Cada tarea escribe su salida en S3 y la siguiente la
lee. Las rutas dependen solo de la fecha: `intermediate/{fecha}/...` y `results/{fecha}/...`.

**Imagen de la API: `python:3.12-slim-bookworm`.** El enunciado sugiere
`3.12-slim-bullseye` como ejemplo, pero esa variante no recibe actualizaciones
desde julio de 2025.

**S3 local con RustFS.** La imagen oficial de MinIO dejó de publicarse en Docker
Hub; RustFS habla la misma API de S3, así que `boto3` funciona igual.

**Airflow en local con `standalone`.** Levanta todos los procesos en un solo
contenedor. En la EC2 se levantan por separado con `-D`, como pide el enunciado.
