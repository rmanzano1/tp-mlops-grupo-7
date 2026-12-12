# Deploy en AWS

Cómo quedó desplegado el sistema en AWS (grupo 7, 12/12/2026) y cómo apagarlo y
volver a levantarlo. El código es el mismo que en local; solo cambian las
variables de entorno.

## Recursos

Todo en la región **us-east-2 (Ohio)**.

| Servicio | Recurso | Detalle |
|---|---|---|
| S3 | `grupo-7-tp-mlops-2026-...` | Datos crudos en `raw/`; el pipeline escribe `intermediate/` y `results/` |
| EC2 | `grupo-7-2026-airflow` | `t2.small`, Ubuntu 26.04, Python 3.14, Airflow 3.3.2. Key pair `grupo-7-2026-keypair` |
| RDS | `grupo-7-2026-rds` | PostgreSQL 18.3, `db.t4g.micro`, usuario `grupo7`. Bases `recommendations` y `airflow` |
| ECR | `grupo-7-2026-api` | Imagen de la API, tags `entrega` y `latest` |
| ECS Express Mode | `grupo-7-2026-api-v3` (cluster `default`) | Usa la imagen `entrega`. Puerto 8000, health check `/health` |

- Endpoint de la RDS: `ENDPOINT-RDS`
- URL de la API y de Airflow: se informan en la entrega del campus.

Las contraseñas y las claves de AWS no están en este repo. Los valores en
mayúsculas (`ID-CUENTA`, `ID-INSTANCIA`, `ENDPOINT-RDS`, `SG-...`, `DNS-EC2`)
reemplazan a los identificadores reales.

### Red

| Security group | Permite |
|---|---|
| `launch-wizard-12` (EC2) | SSH (22) desde cualquier IP, como en la clase. Para la corrección, también la UI de Airflow (8080) |
| `rds-ec2-9` (RDS, `SG-RDS`) | PostgreSQL (5432) solo desde `ec2-rds-9` (la EC2, `SG-EC2`) y desde `default-grupo-7-2026-api-v3-…` (la API en ECS, `SG-API`) |

La RDS no tiene acceso público.

## Cómo se armó

El orden importa: la RDS se crea **después** de la EC2 para poder elegir
"Connect to an EC2 compute resource", que crea solo los security groups.

1. **S3.** Bucket creado desde la consola, con clase Standard y el cifrado por
   defecto (SSE-S3). Los tres archivos se subieron a `raw/`.
2. **EC2.** Launch instance con los valores de la tabla, 16 GiB de disco gp3.
3. **RDS.** *Full configuration* → PostgreSQL 18 → template *Sandbox* (el que
   antes se llamaba "Free tier") → Single-AZ → `db.t4g.micro`.
   - *Connect to an EC2 compute resource* → `grupo-7-2026-airflow`.
   - Initial database name: `recommendations`.
   - Desactivados: backups, cifrado, auto minor version upgrade y *Collect
     detailed database metrics* (los dos últimos usan KMS, sobre el que el
     usuario del grupo no tiene permisos).
   - Desde la EC2: `CREATE DATABASE airflow;`
4. **Airflow en la EC2**, como en la clase 3, dentro de un venv (Ubuntu 26.04
   no permite `pip install` sobre el Python del sistema):

   ```bash
   sudo apt install -y python3-venv postgresql-client
   python3 -m venv ~/airflow-venv && source ~/airflow-venv/bin/activate
   AIRFLOW_VERSION=3.3.2
   PYTHON_VERSION="$(python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
   CONSTRAINT_URL="https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"
   pip install "apache-airflow[postgres]==${AIRFLOW_VERSION}" --constraint "${CONSTRAINT_URL}"
   pip install psycopg2-binary boto3 pandas
   ```

   - `airflow db migrate` una vez para generar `~/airflow/airflow.cfg`.
   - En `airflow.cfg`: `sql_alchemy_conn = postgresql+psycopg2://grupo7:CONTRASEÑA@ENDPOINT-RDS:5432/airflow`
     y `parallelism = 4`. Después `airflow db migrate` de nuevo.
   - 2 GB de swap (ver [errores](#errores-encontrados)).
   - DAGs copiados desde la máquina local:
     `scp -i ~/.ssh/grupo-7-2026-keypair.pem -r pipeline/dags ubuntu@DNS-EC2:~/airflow/`
   - Variables de entorno al final de `~/.bashrc`: `DB_HOST`, `DB_PORT`,
     `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `S3_BUCKET`, `AWS_DEFAULT_REGION`,
     `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`. La cuenta no tiene roles IAM
     para instancias, así que boto3 usa las claves del grupo.
   - Procesos como daemons y DAG activado:
     `airflow api-server -D`, `airflow scheduler -D`, `airflow dag-processor -D`,
     `airflow dags unpause recommendations`.
5. **ECR.** Imagen construida para x86_64 desde este repo y subida desde la
   máquina local:

   ```bash
   REGISTRO=ID-CUENTA.dkr.ecr.us-east-2.amazonaws.com
   aws ecr create-repository --repository-name grupo-7-2026-api --region us-east-2
   aws ecr get-login-password --region us-east-2 | docker login --username AWS --password-stdin $REGISTRO
   docker build --platform linux/amd64 -t $REGISTRO/grupo-7-2026-api:entrega -t $REGISTRO/grupo-7-2026-api:latest api/
   docker push $REGISTRO/grupo-7-2026-api:entrega
   docker push $REGISTRO/grupo-7-2026-api:latest
   ```

6. **ECS Express Mode.** Servicio `grupo-7-2026-api-v3`, creado el 12/12. Imagen
   `grupo-7-2026-api:entrega`, x86_64, roles existentes `ecsTaskExecutionRole` y
   `ecsInfrastructureRoleForExpressServices`, puerto 8000, health check
   `/health`, variables `DB_*`, 0,5 vCPU y 1 GB, mínimo y máximo 1 tarea.

   Los dos servicios anteriores (`grupo-7-2026-api` y `grupo-7-2026-api-v2`)
   fueron eliminados el 3/12 y el 11/12. Se usó un nombre nuevo cada vez porque
   no se puede repetir mientras el anterior sigue en *Draining*.
7. **Regla de red API → RDS.** Cada servicio nuevo de ECS tiene su propio
   security group, así que hay que repetirla si se vuelve a crear:

   ```bash
   aws ec2 authorize-security-group-ingress --region us-east-2 \
     --group-id SG-RDS --protocol tcp --port 5432 \
     --source-group SG-API
   ```

## Apagado

**Los servicios quedan pausados desde la entrega (14/12) hasta la corrección
(17/12).** Estos pasos son para después.

En este orden. Todos los comandos se corren desde una máquina con el AWS CLI
configurado para el grupo (`aws sts get-caller-identity` tiene que mostrar
`grupo-7-2026`).

1. **API (ECS):** bajar a 0 tareas. El servicio y su URL se conservan.

   ```bash
   aws ecs update-express-gateway-service --region us-east-2 \
     --service-arn arn:aws:ecs:us-east-2:ID-CUENTA:service/default/grupo-7-2026-api-v3 \
     --scaling-target minTaskCount=0,maxTaskCount=1
   aws ecs update-service --region us-east-2 --cluster default \
     --service grupo-7-2026-api-v3 --desired-count 0
   ```

2. **EC2:** *Instance state → **Stop** instance*. **Nunca *Terminate***: borra
   el disco con Airflow, la configuración y los DAGs.

   ```bash
   aws ec2 stop-instances --region us-east-2 --instance-ids ID-INSTANCIA
   ```

3. **RDS:** *Actions → Stop temporarily*.

   ```bash
   aws rds stop-db-instance --region us-east-2 --db-instance-identifier grupo-7-2026-rds
   ```

   **AWS vuelve a encender la RDS sola a los 7 días.** Si pasa una semana
   apagada, hay que revisar su estado y detenerla de nuevo.

4. **Puerto 8080:** quitar la regla de `launch-wizard-12`, para que la UI de
   Airflow no quede expuesta a internet.

Verificación: la EC2 en `stopped`, la RDS en `stopped` y el servicio de ECS con
0 tareas corriendo.

```bash
aws ec2 describe-instances --region us-east-2 --instance-ids ID-INSTANCIA --query 'Reservations[0].Instances[0].State.Name'
aws rds describe-db-instances --region us-east-2 --db-instance-identifier grupo-7-2026-rds --query 'DBInstances[0].DBInstanceStatus'
aws ecs describe-services --region us-east-2 --cluster default --services grupo-7-2026-api-v3 --query 'services[0].runningCount'
```

## Reencendido

Si se apagó algún servicio, se vuelve a levantar en este orden:

1. **RDS primero** (tarda unos minutos):

   ```bash
   aws rds start-db-instance --region us-east-2 --db-instance-identifier grupo-7-2026-rds
   ```

   Esperar a que esté `available`.

2. **EC2:**

   ```bash
   aws ec2 start-instances --region us-east-2 --instance-ids ID-INSTANCIA
   aws ec2 describe-instances --region us-east-2 --instance-ids ID-INSTANCIA \
     --query 'Reservations[0].Instances[0].PublicDnsName' --output text
   ```

   Sin una Elastic IP, el DNS público cambia cada vez que la instancia se
   enciende, y con él la URL de Airflow.

3. **Airflow** (por SSH, con el DNS nuevo):

   ```bash
   ssh -i ~/.ssh/grupo-7-2026-keypair.pem ubuntu@DNS-EC2
   source ~/airflow-venv/bin/activate
   source ~/.bashrc
   rm -f ~/airflow/*.pid          # quedan de la sesión anterior
   airflow api-server -D
   airflow scheduler -D
   airflow dag-processor -D
   ```

   Las variables de entorno y la configuración siguen en el disco; solo hay que
   volver a levantar los procesos. Por `catchup=True`, el scheduler procesa solo
   los días que quedaron pendientes mientras estuvo apagado (de a 3 por vez).

4. **API (ECS):** volver a 1 tarea. Si el servicio fue eliminado, hay que crearlo
   de nuevo (pasos 6 y 7 de [Cómo se armó](#cómo-se-armó)): cambian la URL y el
   security group de la API.

   ```bash
   aws ecs update-express-gateway-service --region us-east-2 \
     --service-arn arn:aws:ecs:us-east-2:ID-CUENTA:service/default/grupo-7-2026-api-v3 \
     --scaling-target minTaskCount=1,maxTaskCount=1
   ```

5. **Verificar:**

   ```bash
   curl https://URL-DE-LA-API/health
   curl https://URL-DE-LA-API/stats/
   ```

   En `/stats/`, `latest_date` tiene que ser el día anterior al de hoy (después
   de que termine el catchup).

### Ver la UI de Airflow

Con el puerto 8080 abierto en `launch-wizard-12`, se entra desde el navegador a
`http://DNS-EC2:8080`. Si está cerrado, se puede ver con un túnel SSH y entrando
a http://localhost:8080:

```bash
ssh -i ~/.ssh/grupo-7-2026-keypair.pem -L 8080:localhost:8080 ubuntu@DNS-EC2
```

El usuario es `admin`. La contraseña está en
`~/airflow/simple_auth_manager_passwords.json.generated`, dentro de la EC2.

## Errores encontrados

Los que aparecieron durante este deploy, con su causa y solución.

| Síntoma | Causa | Solución |
|---|---|---|
| `airflow db migrate` falla con `No module named 'asyncpg'` | Airflow 3 abre además una conexión asincrónica a su base de metadata; con PostgreSQL usa el driver `asyncpg`, que no viene con `pip install apache-airflow` | Instalar el extra oficial: `pip install "apache-airflow[postgres]==3.3.2" --constraint …` |
| Las tareas fallan con `httpx.ConnectError: Connection refused`; `dmesg` muestra `Out of memory: Killed process … (airflow api_ser)` | La `t2.small` tiene 2 GB sin swap. Al arrancar el catchup, el LocalExecutor abrió 8 workers de ~120 MB y Linux mató el api-server; en Airflow 3 las tareas le reportan su estado a él | 2 GB de swap y `[core] parallelism = 4` en `airflow.cfg`. Las tareas fallidas se recuperaron solas con los reintentos del DAG |
| `docker login` a ECR falla con `pass not initialized` | Docker Desktop en Linux guarda las credenciales con `pass`, que no estaba inicializado | Hacer el login y el push con una configuración temporal: `DOCKER_CONFIG=$(mktemp -d)` (o inicializar `pass`) |
| Errores de KMS en el formulario de RDS (`kms:ListAliases`) | El usuario del grupo no tiene permisos sobre KMS | Desactivar el cifrado y las métricas detalladas de la RDS |
| `psql` se queda en `(END)` | El resultado se abre en un paginador | Apretar `q`, o agregar `-P pager=off` |
| `password authentication failed` + `no pg_hba.conf entry … no encryption` | Contraseña mal escrita en `sql_alchemy_conn`. El segundo mensaje es el reintento sin SSL, que la RDS rechaza | Corregir la contraseña. Si tiene caracteres especiales, codificarla para URL y escribir `%` como `%%` en `airflow.cfg` |

### Otros errores posibles

| Síntoma | Causa probable |
|---|---|
| Timeout al conectar a RDS | Falta la regla en el security group de la RDS |
| `AccessDenied` en S3 desde la EC2 | Faltan las variables `AWS_*` en el entorno del scheduler |
| La tarea de ECS se reinicia en loop | Health check mal configurado (path o puerto) |
| `exec format error` en ECS | Imagen construida para ARM: usar `--platform linux/amd64` |
| La API responde 503 | La API no llega a la base: revisar variables `DB_*` y la regla de red |
