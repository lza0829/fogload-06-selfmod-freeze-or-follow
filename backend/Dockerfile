FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc gdb binutils libc6-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt
COPY engine /app/engine
COPY harness /app/harness
COPY samples /app/samples
COPY backend /app/backend
COPY data /app/data
RUN chmod +x /app/samples/build.sh && /app/samples/build.sh
ENV PYTHONPATH=/app
ENV FOGLOAD_SAMPLES=/app/samples
ENV FOGLOAD_RUNS=/app/data/runs
EXPOSE 14600
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "14600"]
