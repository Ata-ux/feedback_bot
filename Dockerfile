FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    libjpeg-dev \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .
COPY bot/*.py bot/
COPY bot/instruction.txt bot/

RUN mkdir -p /app/data \
    && groupadd -r botuser && useradd -r -g botuser botuser \
    && chown -R botuser:botuser /app

USER botuser

CMD ["python", "main.py"]
