# Debian 12 (bookworm). La variante bullseye ya no recibe actualizaciones.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Dependencias antes que el código: la capa se reutiliza mientras no cambien.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ .

# El proceso no corre como root.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# uvicorn sirve la API; el puerto se toma de $PORT.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
