"""Cliente MinIO/S3 para ml-engine.

Dos clientes:
  _internal_s3()  → usa hostname interno (minio:9000) para leer datos.
  _public_s3()    → usa MINIO_PUBLIC_URL para generar URLs presignadas
                    accesibles desde el navegador.
"""

from __future__ import annotations

import json
import os

import boto3
from botocore.config import Config

_ENDPOINT_INTERNAL = os.getenv("MINIO_ENDPOINT_URL", "http://minio:9000")
_ENDPOINT_PUBLIC = os.getenv("MINIO_PUBLIC_URL", "http://localhost:9000")
_USER = os.getenv("MINIO_ROOT_USER", "sedalert-admin")
_PASS = os.getenv("MINIO_ROOT_PASSWORD", "")
_CFG = Config(signature_version="s3v4")


def _s3(endpoint: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=_USER,
        aws_secret_access_key=_PASS,
        region_name="us-east-1",
        config=_CFG,
    )


def object_exists(bucket: str, key: str) -> bool:
    try:
        _s3(_ENDPOINT_INTERNAL).head_object(Bucket=bucket, Key=key)
        return True
    except Exception:
        return False


def get_bytes(bucket: str, key: str) -> bytes:
    resp = _s3(_ENDPOINT_INTERNAL).get_object(Bucket=bucket, Key=key)
    return resp["Body"].read()


def get_json(bucket: str, key: str) -> dict:
    return json.loads(get_bytes(bucket, key))


def presigned_url(bucket: str, key: str, expires: int = 3_600) -> str:
    """URL firmada accesible desde el navegador (usa MINIO_PUBLIC_URL)."""
    return _s3(_ENDPOINT_PUBLIC).generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires,
    )
