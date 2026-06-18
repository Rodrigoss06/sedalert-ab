"""Canal ntfy (self-hosted push notifications).

Envía alertas AMARILLO y ROJO al servidor ntfy local.
URL interna: http://ntfy:80 (Docker service name)
Tópico por defecto: sedalert-alerts
"""

from __future__ import annotations

import logging
import os
from typing import Any

log = logging.getLogger(__name__)

NTFY_URL = os.getenv("NTFY_URL", "http://ntfy:80")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "sedalert-alerts")

_PRIORITY = {"AMARILLO": "high", "ROJO": "urgent"}
_TAGS = {
    "AMARILLO": ["warning", "water"],
    "ROJO": ["rotating_light", "warning", "water"],
}


async def send_ntfy(
    alert_level: str,
    sensor_type: str,
    location: str,
    value: float,
    unit: str,
    threshold: float,
    extra: dict[str, Any] | None = None,
) -> bool:
    """
    Envía una notificación push al servidor ntfy self-hosted.
    Retorna True si se envió exitosamente.
    """
    import httpx  # lazy import

    title = f"SedAlert-AB · {alert_level} — {sensor_type.replace('_',' ').title()}"
    body = (
        f"Sensor: {location}\n"
        f"Valor: {value:.2f} {unit} (umbral: {threshold:.2f} {unit})\n"
        f"Nivel: {alert_level}\n"
    )
    if alert_level == "ROJO":
        body += "\n⚠ RN-02/RN-03: Notificar a AUTODEMA y ANA inmediatamente."

    headers = {
        "Title": title,
        "Priority": _PRIORITY.get(alert_level, "default"),
        "Tags": ",".join(_TAGS.get(alert_level, ["warning"])),
        "Content-Type": "text/plain; charset=utf-8",
    }

    url = f"{NTFY_URL}/{NTFY_TOPIC}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(url, content=body.encode(), headers=headers)
            resp.raise_for_status()
            log.info("ntfy enviado [%s]: %s → %s", alert_level, sensor_type, url)
            return True
    except Exception as exc:
        log.error("Error enviando ntfy: %s", exc)
        return False
