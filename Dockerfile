FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    IPMA_DUCKDB_PATH=/data/ipma.duckdb

WORKDIR /app

# Dependências primeiro: esta camada fica em cache enquanto o requirements.txt não mudar
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ipma_pipeline ipma_pipeline
COPY dbt_project dbt_project

# Utilizador sem privilégios; o dbt escreve em dbt_project/target e logs, e a base fica em /data
RUN useradd --create-home app && mkdir /data && chown -R app /app /data
USER app
VOLUME /data

ENTRYPOINT ["python", "-m", "ipma_pipeline"]
CMD ["run"]
