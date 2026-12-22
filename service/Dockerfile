FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY certs/host-proxy-ca.crt /usr/local/share/ca-certificates/host-proxy-ca.crt
RUN update-ca-certificates
COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir -r /app/requirements.txt
COPY service /app/service
COPY frontend /app/frontend
COPY admin_dashboard /app/admin_dashboard
COPY scripts/chunk_documents.py scripts/reindex_knowledge_base.py scripts/index_general_controls.py /app/scripts/

EXPOSE 8000
CMD ["uvicorn", "service.main:app", "--host", "0.0.0.0", "--port", "8000"]

