FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml .
RUN uv pip install --system --no-cache \
    "streamlit>=1.40" \
    "streamlit-autorefresh>=1.0" \
    "streamlit-folium>=0.20" \
    "plotly>=5.22" \
    "httpx>=0.27" \
    "pandas>=2.2" \
    "folium>=0.17"

COPY src/ ./src/

EXPOSE 8501

CMD ["streamlit", "run", "src/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--server.enableCORS=false", \
     "--server.enableXsrfProtection=false"]
