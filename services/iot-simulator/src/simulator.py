"""SedAlert-AB · IoT Simulator — RF-04

Genera telemetría realista de turbidez, nivel de agua y precipitación
y la envía vía HTTP al ml-engine cada INTERVAL_SECONDS segundos.

Sensores simulados:
  - turb_bocatoma_001   : turbidez bocatoma Aguada Blanca (sensor crítico RN-02)
  - turb_sumbay_001     : turbidez subcuenca Sumbay (upstream)
  - level_bocatoma_001  : nivel de agua bocatoma
  - precip_cuenca_001   : precipitación cuenca alta Sumbay
"""

import asyncio
import logging
import math
import os
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [simulator] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

API_URL = os.getenv("API_URL", "http://ml-engine:8000")
INTERVAL = float(os.getenv("IOT_INTERVAL_SECONDS", "15"))
STARTUP_RETRY_SECONDS = 5

# ── Rangos físicos plausibles para validación RN-15 ──────────────────────────
PHYSICAL_RANGES = {
    "turbidity":     (1.0,   3_000.0),   # NTU
    "water_level":   (0.0,   10.0),      # m
    "precipitation": (0.0,   200.0),     # mm/h
}


@dataclass
class SensorState:
    """Estado interno de cada sensor (random walk con eventos)."""

    sensor_id: str
    sensor_type: str
    location: str
    unit: str

    # Parámetros de simulación
    base: float          # valor base en condiciones normales
    noise_std: float     # desviación estándar del ruido blanco
    min_val: float       # mínimo físico
    max_val: float       # máximo físico

    # Estado de evento activo
    in_event: bool = False
    event_value: float = 0.0
    event_ticks_left: int = 0

    # Valor actual
    current: float = field(init=False)

    def __post_init__(self) -> None:
        self.current = self.base

    def _diurnal_factor(self) -> float:
        """Mayor actividad en horas de tarde por insolación y viento (solo turbidez)."""
        if self.sensor_type != "turbidity":
            return 1.0
        hour = datetime.now().hour
        # Pico ~15h, mínimo ~5h
        return 1.0 + 0.25 * math.sin(math.pi * (hour - 5) / 12)

    def next_value(self) -> tuple[float, bool]:
        """
        Devuelve (valor, is_anomaly).
        Genera un evento esporádico con probabilidad ~5% por lectura.
        """
        # Activar nuevo evento si no hay uno en curso
        if not self.in_event and random.random() < 0.05:
            self.in_event = True
            # Magnitud del evento: turbidez puede superar 200 NTU (ROJO, RN-02)
            if self.sensor_type == "turbidity":
                self.event_value = random.uniform(self.base * 1.5, min(self.max_val, self.base * 5))
            else:
                self.event_value = random.uniform(self.base * 1.3, min(self.max_val, self.base * 2.5))
            self.event_ticks_left = random.randint(3, 10)
            log.info("Evento iniciado en %s: %.1f %s por %d lecturas",
                     self.sensor_id, self.event_value, self.unit, self.event_ticks_left)

        if self.in_event:
            target = self.event_value
            self.event_ticks_left -= 1
            if self.event_ticks_left <= 0:
                self.in_event = False
        else:
            target = self.base * self._diurnal_factor()

        # Random walk hacia el target con ruido gaussiano
        self.current = self.current + 0.4 * (target - self.current) + random.gauss(0, self.noise_std)
        self.current = max(self.min_val, min(self.max_val, self.current))

        # RN-15: marcar como anomalía si está fuera del rango físico plausible
        phys_min, phys_max = PHYSICAL_RANGES[self.sensor_type]
        is_anomaly = not (phys_min <= self.current <= phys_max)

        return round(self.current, 2), is_anomaly


# ── Definición de sensores ────────────────────────────────────────────────────

SENSORS: list[SensorState] = [
    SensorState(
        sensor_id="turb_bocatoma_001",
        sensor_type="turbidity",
        location="bocatoma_aguada_blanca",
        unit="NTU",
        base=65.0,
        noise_std=8.0,
        min_val=5.0,
        max_val=800.0,
    ),
    SensorState(
        sensor_id="turb_sumbay_001",
        sensor_type="turbidity",
        location="sumbay_upstream",
        unit="NTU",
        base=45.0,
        noise_std=10.0,
        min_val=5.0,
        max_val=600.0,
    ),
    SensorState(
        sensor_id="level_bocatoma_001",
        sensor_type="water_level",
        location="bocatoma_aguada_blanca",
        unit="m",
        base=2.1,
        noise_std=0.05,
        min_val=0.1,
        max_val=8.0,
    ),
    SensorState(
        sensor_id="precip_cuenca_001",
        sensor_type="precipitation",
        location="cuenca_alta_sumbay",
        unit="mm/h",
        base=2.0,
        noise_std=2.0,
        min_val=0.0,
        max_val=80.0,
    ),
]


async def wait_for_api(client: httpx.AsyncClient) -> None:
    log.info("Esperando ml-engine en %s ...", API_URL)
    while True:
        try:
            resp = await client.get(f"{API_URL}/health", timeout=3.0)
            if resp.status_code == 200:
                log.info("ml-engine disponible.")
                return
        except Exception:
            pass
        await asyncio.sleep(STARTUP_RETRY_SECONDS)


async def publish(client: httpx.AsyncClient, sensor: SensorState) -> None:
    value, is_anomaly = sensor.next_value()
    payload = {
        "sensor_id": sensor.sensor_id,
        "sensor_type": sensor.sensor_type,
        "location": sensor.location,
        "value": value,
        "unit": sensor.unit,
        "is_anomaly": is_anomaly,
        "source": "iot-simulator",
    }
    try:
        resp = await client.post(f"{API_URL}/ingest", json=payload, timeout=5.0)
        resp.raise_for_status()
        if is_anomaly:
            log.warning("ANOMALÍA detectada — %s: %.2f %s", sensor.sensor_id, value, sensor.unit)
        else:
            log.debug("OK %s: %.2f %s", sensor.sensor_id, value, sensor.unit)
    except Exception as exc:
        log.error("Error al publicar %s: %s", sensor.sensor_id, exc)


async def main() -> None:
    async with httpx.AsyncClient() as client:
        await wait_for_api(client)
        log.info("Iniciando loop de simulación — intervalo %.0fs, %d sensores",
                 INTERVAL, len(SENSORS))
        while True:
            tasks = [publish(client, s) for s in SENSORS]
            await asyncio.gather(*tasks)
            await asyncio.sleep(INTERVAL)


if __name__ == "__main__":
    asyncio.run(main())
