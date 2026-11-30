# Isolated Great Expectations runner for the FinPath monthly pipeline.
# The Airflow DAG launches this image via DockerOperator so data-quality code
# never runs inside the scheduler.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/ge

COPY great_expectations/requirements.txt /opt/ge/requirements.txt
RUN pip install --no-cache-dir -r /opt/ge/requirements.txt

COPY great_expectations /opt/ge

ENTRYPOINT ["python", "/opt/ge/run_checks.py"]
