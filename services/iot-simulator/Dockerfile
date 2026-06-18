FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml .
RUN uv pip install --system --no-cache "httpx>=0.27"

COPY src/ ./src/

CMD ["python", "-m", "src.simulator"]
