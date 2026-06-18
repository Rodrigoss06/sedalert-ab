"""Canal email via Mailpit (dev) / SMTP.

En desarrollo: SMTP → Mailpit (captura todos los correos, no los envía al exterior).
SMTP host: mailpit:1025 (Docker service name)
"""

from __future__ import annotations

import logging
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

log = logging.getLogger(__name__)

SMTP_HOST = os.getenv("SMTP_HOST", "mailpit")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_FROM = os.getenv("SMTP_FROM", "alertas@sedalert.local")
SMTP_TO_ROJO = os.getenv("SMTP_TO_ROJO", "autodema@sedalert.local,ana@sedalert.local")
SMTP_TO_AMARILLO = os.getenv("SMTP_TO_AMARILLO", "operador@sedalert.local")


def _recipients(alert_level: str) -> list[str]:
    if alert_level == "ROJO":
        raw = SMTP_TO_ROJO
    else:
        raw = SMTP_TO_AMARILLO
    return [r.strip() for r in raw.split(",") if r.strip()]


async def send_email(
    alert_level: str,
    sensor_type: str,
    location: str,
    value: float,
    unit: str,
    threshold: float,
    extra: dict[str, Any] | None = None,
) -> bool:
    """
    Envía correo de alerta vía SMTP a Mailpit (dev) o servidor configurado.
    Retorna True si se envió exitosamente.
    """
    import aiosmtplib  # lazy import

    recipients = _recipients(alert_level)
    if not recipients:
        log.warning("No hay destinatarios configurados para %s", alert_level)
        return False

    icon = "🔴" if alert_level == "ROJO" else "🟡"
    subject = f"{icon} SedAlert-AB [{alert_level}] {sensor_type.replace('_',' ').title()} @ {location}"

    rn_note = (
        "\n\n⚠ RN-02/RN-03: Este evento ROJO requiere notificación inmediata a "
        "AUTODEMA y ANA según el protocolo de respuesta del sistema."
        if alert_level == "ROJO"
        else ""
    )

    body_plain = (
        f"ALERTA {alert_level} — SedAlert-AB\n"
        f"{'='*50}\n\n"
        f"Sensor:    {sensor_type.replace('_',' ').title()}\n"
        f"Ubicación: {location}\n"
        f"Valor:     {value:.2f} {unit}\n"
        f"Umbral:    {threshold:.2f} {unit}\n"
        f"Nivel:     {alert_level}\n"
        f"{rn_note}\n\n"
        f"Sistema: SedAlert-AB · Cuenca Quilca-Chili, Arequipa, Perú\n"
        f"Proyecto: II Aquathón 'Juntos por el Agua' 2026, Reto 1"
    )

    body_html = f"""
    <html><body style="font-family:sans-serif;color:#1e293b">
      <div style="background:#{'450a0a' if alert_level=='ROJO' else '422006'};
                  border-left:4px solid #{'ef4444' if alert_level=='ROJO' else 'eab308'};
                  padding:1rem;border-radius:4px;color:#f1f5f9;margin-bottom:1rem">
        <strong>{icon} ALERTA {alert_level}</strong> — SedAlert-AB
      </div>
      <table style="border-collapse:collapse;width:100%;max-width:500px">
        <tr><td style="padding:4px 8px;color:#64748b">Sensor</td>
            <td style="padding:4px 8px"><strong>{sensor_type.replace('_',' ').title()}</strong></td></tr>
        <tr><td style="padding:4px 8px;color:#64748b">Ubicación</td>
            <td style="padding:4px 8px">{location}</td></tr>
        <tr><td style="padding:4px 8px;color:#64748b">Valor medido</td>
            <td style="padding:4px 8px"><strong>{value:.2f} {unit}</strong></td></tr>
        <tr><td style="padding:4px 8px;color:#64748b">Umbral</td>
            <td style="padding:4px 8px">{threshold:.2f} {unit}</td></tr>
      </table>
      {'<p style="background:#7f1d1d;color:#fca5a5;padding:8px;border-radius:4px;margin-top:1rem">⚠ RN-02/RN-03: Notificar inmediatamente a AUTODEMA y ANA.</p>' if alert_level == 'ROJO' else ''}
      <p style="color:#475569;font-size:0.85rem;margin-top:2rem">
        SedAlert-AB · Cuenca Quilca-Chili, Arequipa, Perú<br>
        II Aquathón "Juntos por el Agua" 2026, Reto 1
      </p>
    </body></html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(body_plain, "plain", "utf-8"))
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    try:
        await aiosmtplib.send(
            msg,
            hostname=SMTP_HOST,
            port=SMTP_PORT,
            start_tls=False,
            use_tls=False,
        )
        log.info("email enviado [%s] a %s", alert_level, recipients)
        return True
    except Exception as exc:
        log.error("Error enviando email: %s", exc)
        return False
