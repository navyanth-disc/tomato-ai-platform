FROM python:3.11-slim

WORKDIR /app
COPY connecting_services/mcp_analytics/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY connecting_services/__init__.py /app/connecting_services/__init__.py
COPY connecting_services/mcp_analytics /app/connecting_services/mcp_analytics

ENV PYTHONPATH=/app
EXPOSE 8002
CMD ["python", "-m", "connecting_services.mcp_analytics.orchestration.server"]

