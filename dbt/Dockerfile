# Isolated dbt Core runner. Kept separate from the API image so transformations
# can be upgraded/run independently of the application runtime.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/dbt

COPY dbt/requirements.txt /opt/dbt/requirements.txt
RUN pip install --no-cache-dir -r /opt/dbt/requirements.txt

COPY dbt /opt/dbt

ENTRYPOINT ["dbt"]
CMD ["run", "--project-dir", "/opt/dbt", "--profiles-dir", "/opt/dbt"]
