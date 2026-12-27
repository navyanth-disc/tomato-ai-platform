FROM python:3.11-slim

WORKDIR /app
COPY connecting_services/refund_agent/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY connecting_services/__init__.py /app/connecting_services/__init__.py
COPY connecting_services/refund_agent /app/connecting_services/refund_agent

ENV PYTHONPATH=/app
CMD ["python", "-m", "connecting_services.refund_agent.orchestration.agent"]

