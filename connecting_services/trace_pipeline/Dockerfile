FROM python:3.11-slim

WORKDIR /app
COPY connecting_services/trace_pipeline/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY connecting_services/__init__.py /app/connecting_services/__init__.py
COPY connecting_services/trace_pipeline /app/connecting_services/trace_pipeline
COPY backend/datastores/opensearch /app/backend/datastores/opensearch

ENV PYTHONPATH=/app
CMD ["python", "-m", "connecting_services.trace_pipeline.orchestration.worker"]

