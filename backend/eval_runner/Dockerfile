FROM python:3.11-slim

WORKDIR /app
COPY backend/eval_runner/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend/__init__.py /app/backend/__init__.py
COPY backend/eval_runner /app/backend/eval_runner

ENV PYTHONPATH=/app
CMD ["python", "-m", "backend.eval_runner.orchestration.runner"]

