FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

WORKDIR /app
COPY . /app
EXPOSE 24363

CMD ["python3", "-m", "coldlanes", "--db", "/app/data/coldlanes.db", "serve", "--host", "0.0.0.0", "--port", "24363"]

