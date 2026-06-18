# dashboard-legacy — Streamlit (archivado)

Este directorio contiene el dashboard original de SedAlert-AB construido con Streamlit (10 pestañas).

**Estado:** DEPRECATED — reemplazado por el nuevo dashboard Next.js 15 en `services/dashboard/`.

Para levantar la versión legacy puntualmente:
```bash
docker build -t sedalert-dashboard-legacy .
docker run -p 8501:8501 sedalert-dashboard-legacy
```
