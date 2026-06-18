# SedAlert-AB · SWAT+ service
# Imagen multi-stage:
#   Stage 1 (builder): compila el binario SWAT+ desde source (GitHub, gfortran)
#   Stage 2 (runtime): Python 3.12 + binario compilado + parser/importer

# ─────────────────────────────────────────────────────────────────────────────
# Stage 1 — Compilar SWAT+ desde source
# Fuente: https://github.com/swat-model/swatplus
# Requiere gfortran + cmake. Compilación ~3-5 min la primera vez (cacheada).
# ─────────────────────────────────────────────────────────────────────────────
FROM ubuntu:22.04 AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        git \
        gfortran \
        cmake \
        make \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Clonar el repositorio oficial de SWAT+ (rama main = versión estable más reciente)
# Si no hay acceso a internet en build, montar el source manualmente y usar COPY.
RUN git clone --depth=1 https://github.com/swat-model/swatplus.git swatplus || \
    echo "WARNING: No se pudo clonar swatplus. Coloca el binario en /usr/local/bin/swatplus manualmente."

RUN if [ -d swatplus ]; then \
        mkdir -p swatplus/build && \
        cd swatplus/build && \
        cmake -DCMAKE_BUILD_TYPE=Release .. 2>&1 | tail -5 && \
        make -j"$(nproc)" 2>&1 | tail -10 && \
        find . -name "swatplus" -o -name "swat+" -o -name "SWAT+" | head -3; \
    fi

# Buscar el binario compilado (el nombre puede variar según la versión)
RUN find /build -type f \( -name "swatplus" -o -name "swat+" -o -name "SWAT+" \) \
        -exec cp {} /usr/local/bin/swatplus \; 2>/dev/null || \
    echo "#!/bin/sh\necho 'SWAT+ binary not available. Place swatplus binary in /usr/local/bin/swatplus'" \
        > /usr/local/bin/swatplus && chmod +x /usr/local/bin/swatplus

# ─────────────────────────────────────────────────────────────────────────────
# Stage 2 — Runtime Python
# ─────────────────────────────────────────────────────────────────────────────
FROM python:3.12-slim

LABEL org.opencontainers.image.title="SedAlert-AB SWAT+ Service"
LABEL org.opencontainers.image.description="SWAT+ runner + output parser + PostgreSQL importer"

# Runtime: solo libgfortran (para ejecutar el binario compilado)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgfortran5 \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/bin/swatplus /usr/local/bin/swatplus
RUN chmod +x /usr/local/bin/swatplus

# uv para gestión de dependencias (como indica CLAUDE.md)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml .
RUN uv pip install --system --no-cache \
    asyncpg \
    psycopg2-binary \
    pandas \
    numpy \
    python-dateutil \
    click

COPY src/ ./src/

# Directorio de datos del proyecto SWAT+ (montado en docker-compose)
RUN mkdir -p /data/swat_project /data/outputs

ENTRYPOINT ["python", "-m", "src.cli"]
CMD ["--help"]
