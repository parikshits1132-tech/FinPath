# Isolated Airflow runtime for the FinPath monthly pipeline (LocalExecutor on
# the shared Postgres instance). Transformations run in their own containers via
# DockerOperator, so the scheduler stays thin.
FROM apache/airflow:2.10.5-python3.12

USER airflow
RUN pip install --no-cache-dir "apache-airflow-providers-docker==3.14.0"
