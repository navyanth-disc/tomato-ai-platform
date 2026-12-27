FROM python:3.11-slim

WORKDIR /app
COPY gateway_services/llm_gateway/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY gateway_services/__init__.py /app/gateway_services/__init__.py
COPY gateway_services/llm_gateway /app/gateway_services/llm_gateway

ENV PYTHONPATH=/app OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
EXPOSE 8000
CMD ["uvicorn", "gateway_services.llm_gateway.orchestration.app:app", "--host", "0.0.0.0", "--port", "8000", "--loop", "uvloop", "--http", "httptools"]

