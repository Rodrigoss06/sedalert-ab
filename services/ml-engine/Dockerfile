FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

# Dependencias (capa cacheada si pyproject.toml no cambia)
COPY pyproject.toml .
RUN uv pip install --system --no-cache \
    "fastapi>=0.115" \
    "uvicorn[standard]>=0.30" \
    "asyncpg>=0.29" \
    "pydantic>=2.7" \
    "pydantic-settings>=2.3" \
    "boto3>=1.34" \
    "xgboost>=2.0" \
    "scikit-learn>=1.4" \
    "pandas>=2.2" \
    "numpy>=1.26" \
    "mlflow>=2.13" \
    "psycopg2-binary>=2.9"

COPY src/ ./src/

# Directorios para modelos (montados como volumen en producción)
RUN mkdir -p /app/models/model_a /app/models/model_b

EXPOSE 8000

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
