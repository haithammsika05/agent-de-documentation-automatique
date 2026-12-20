# Build from the repository root: docker build -f backend/Dockerfile .
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
COPY training/requirements-training.txt training/requirements-training.txt
RUN pip install --no-cache-dir -r backend/requirements.txt  && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu  && pip install --no-cache-dir -r training/requirements-training.txt
COPY backend/app backend/app
COPY training/__init__.py training/__init__.py
COPY training/config.yaml training/config.yaml
COPY training/scripts training/scripts
COPY training/docgen training/docgen
RUN mkdir -p backend/data data models reports training/logs
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
