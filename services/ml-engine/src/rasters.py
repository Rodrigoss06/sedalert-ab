"""SedAlert-AB · ml-engine · Endpoints de rasters GIS.

GET /rasters/{layer}            → metadata JSON + URLs firmadas (GeoTIFF + PNG)
GET /rasters/{layer}/preview.png → PNG colorizado servido directamente desde MinIO
"""

from __future__ import annotations

import io

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from .minio_client import get_bytes, get_json, object_exists, presigned_url

router = APIRouter(prefix="/rasters", tags=["rasters"])

BUCKET = "rasters"


@router.get("/{layer}", summary="Metadata y URLs firmadas de un raster")
async def get_layer_info(layer: str) -> dict:
    """
    Devuelve metadata del layer (bounds, stats, fecha) más URLs presignadas
    para descargar el GeoTIFF y el PNG de previsualización directamente desde MinIO.

    El cliente puede usar preview_url en un folium ImageOverlay si MinIO es
    accesible desde el navegador, o llamar a /rasters/{layer}/preview.png
    para que ml-engine lo sirva como proxy.
    """
    key_meta = f"{layer}/metadata.json"
    if not object_exists(BUCKET, key_meta):
        raise HTTPException(
            status_code=404,
            detail=f"Layer '{layer}' no encontrado. ¿Ya corriste el RUSLE CLI?",
        )

    metadata = get_json(BUCKET, key_meta)
    metadata["tif_url"] = presigned_url(BUCKET, f"{layer}/{layer}.tif")
    metadata["preview_url"] = presigned_url(BUCKET, f"{layer}/preview.png")
    return metadata


@router.get("/{layer}/preview.png", summary="PNG de previsualización (proxy desde MinIO)")
async def get_preview_png(layer: str) -> StreamingResponse:
    """
    Sirve el PNG colorizado del raster directamente desde MinIO.

    Útil cuando MinIO no es accesible desde el navegador del usuario
    (folium ImageOverlay puede apuntar a esta URL en vez de a MinIO directo).
    """
    key = f"{layer}/preview.png"
    if not object_exists(BUCKET, key):
        raise HTTPException(
            status_code=404,
            detail=f"Preview para '{layer}' no disponible.",
        )
    data = get_bytes(BUCKET, key)
    return StreamingResponse(
        io.BytesIO(data),
        media_type="image/png",
        headers={"Cache-Control": "max-age=300"},
    )
