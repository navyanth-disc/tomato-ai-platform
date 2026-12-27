FROM python:3.11-slim

WORKDIR /app
COPY backend/control_plane/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend/__init__.py /app/backend/__init__.py
COPY backend/control_plane /app/backend/control_plane

ENV PYTHONPATH=/app
EXPOSE 8001
CMD ["uvicorn", "backend.control_plane.orchestration.main:app", "--host", "0.0.0.0", "--port", "8001"]

