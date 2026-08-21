FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

ENV PORT=8080
EXPOSE 8080

# Cloud Run injects $PORT; shell form lets it expand.
CMD exec uvicorn server:app --host 0.0.0.0 --port ${PORT}
