"""Modelos Pydantic para la API de ingesta y lecturas."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


SensorType = Literal["turbidity", "water_level", "precipitation"]
AlertLevel = Literal["VERDE", "AMARILLO", "ROJO"]


class SensorReadingIn(BaseModel):
    sensor_id: str
    sensor_type: SensorType
    location: str
    value: float
    unit: str
    is_anomaly: bool = False
    source: str = "iot-simulator"
    time: datetime | None = None  # None → usa timestamp del servidor


class SensorReadingOut(BaseModel):
    time: datetime
    sensor_id: str
    sensor_type: str
    location: str
    value: float = Field(serialization_alias="value")
    unit: str
    is_anomaly: bool
    source: str
    alert_level: AlertLevel

    model_config = {"populate_by_name": True}


class IngestResponse(BaseModel):
    status: str
    time: datetime


class HealthResponse(BaseModel):
    status: str
    db: str
    readings_last_hour: int
