FROM python:3.11-slim

WORKDIR /app

COPY frontend/requirements.txt ./frontend/requirements.txt
RUN pip install --no-cache-dir -r ./frontend/requirements.txt

COPY frontend ./frontend
COPY dataset ./dataset
COPY evaluation ./evaluation
COPY training ./training

ENV PYTHONPATH=/app
WORKDIR /app/frontend

EXPOSE 8501

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
