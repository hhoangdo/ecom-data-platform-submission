FROM vina-bim-shop/spark:4.0.0-iceberg-1.10.1 AS spark-runtime

FROM apache/airflow:2.10.5-python3.12 AS coursework-runtime

ENV SPARK_HOME=/opt/spark \
    JAVA_HOME=/opt/java/openjdk \
    PATH=/opt/spark/bin:/opt/spark/sbin:/opt/java/openjdk/bin:${PATH}

USER root

COPY --from=spark-runtime /opt/spark /opt/spark
COPY --from=spark-runtime /opt/java/openjdk /opt/java/openjdk

RUN apt-get update \
  && apt-get install -y --no-install-recommends docker.io docker-compose-plugin curl \
  && rm -rf /var/lib/apt/lists/*

COPY --from=minio_client /usr/local/bin/mc /usr/local/bin/mc

COPY pyproject.toml README.md /opt/vina-bim-shop/
COPY src /opt/vina-bim-shop/src

USER airflow

# pip stalls while it looks for versions that fit both Airflow and the RAG packages. uv finds them quickly.
RUN uv pip install --no-cache --index-strategy unsafe-best-match \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    "torch==2.13.0+cpu" /opt/vina-bim-shop "apache-airflow==2.10.5" \
    "mcp==1.29.0" "fastapi==0.165.0" "starlette==1.10.0" "uvicorn==0.34.0" "uvicorn-worker==0.3.0" "feast==0.65.0" \
  && python -m pip install --no-cache-dir \
    "numpy==1.26.4" \
    "scipy==1.14.1" \
    "great-expectations==1.17.2"

FROM coursework-runtime AS full

# Airflow 2 uses the 1.6.0 listener. Its parser runs without the optional
# compiled sqlglotc extension, which lacks a wheel for this release.
RUN python -m pip install --no-cache-dir \
    "apache-airflow==2.10.5" \
    "acryl-datahub[datahub-rest]==1.6.0" \
    "patchy==2.8.0" \
    "sqlglot==30.8.0" \
  && python -m pip install --no-cache-dir --no-deps "acryl-datahub-airflow-plugin==1.6.0" \
  && python -c "from datahub_airflow_plugin.datahub_listener import DataHubListener"

RUN python -m venv /home/airflow/datahub-sdk \
  && /home/airflow/datahub-sdk/bin/pip install --no-cache-dir "acryl-datahub[datahub-rest,kafka,trino,dbt]==1.6.0.14" \
  && ln -sfn /home/airflow/datahub-sdk/bin/datahub /home/airflow/.local/bin/datahub

FROM full AS rag

RUN python -m pip install --no-cache-dir \
    "apache-airflow==2.10.5" "feast[postgres,redis]==0.65.0" "numpy>=2,<2.3" "mcp>=1.29.0,<2"
# The release has no mounted folders, so the image holds the files of its one DAG.
COPY infra/orchestration/airflow/dags/rag_index_pipeline.py /opt/airflow/dags/
COPY data/knowledge/operations /opt/vina-bim-shop/data/knowledge/operations
COPY infra/feast /opt/vina-bim-shop/infra/feast

# Keep the existing Compose build target as the default.
FROM full AS default
