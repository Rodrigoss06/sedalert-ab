FROM python:3.12-slim

WORKDIR /app

# rasterio wheel incluye GDAL; libexpat1 es necesaria en Debian Bookworm slim
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY pyproject.toml .
RUN uv pip install --system --no-cache \
    "rasterio>=1.3" \
    "numpy>=2.0" \
    "matplotlib>=3.8" \
    "Pillow>=10.0" \
    "boto3>=1.34"

COPY src/ ./src/

# Uso: docker compose run --rm rusle python -m src.cli ls-factor --synthetic
CMD ["python", "-m", "src.cli", "--help"]
