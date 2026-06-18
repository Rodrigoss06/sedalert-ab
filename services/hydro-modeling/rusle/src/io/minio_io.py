"""I/O MinIO para el servicio RUSLE.

Usa boto3 (compatible con S3 API de MinIO).
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import boto3
from botocore.config import Config

log = logging.getLogger(__name__)

_ENDPOINT = os.getenv("MINIO_ENDPOINT_URL", "http://minio:9000")
_USER = os.getenv("MINIO_ROOT_USER", "sedalert-admin")
_PASS = os.getenv("MINIO_ROOT_PASSWORD", "")


def _s3():
    return boto3.client(
        "s3",
        endpoint_url=_ENDPOINT,
        aws_access_key_id=_USER,
        aws_secret_access_key=_PASS,
        region_name="us-east-1",
        config=Config(signature_version="s3v4"),
    )


def object_exists(bucket: str, key: str) -> bool:
    try:
        _s3().head_object(Bucket=bucket, Key=key)
        return True
    except Exception:
        return False


def download_file(bucket: str, key: str, local_path: str | Path) -> None:
    log.info("MinIO ← %s/%s", bucket, key)
    _s3().download_file(bucket, key, str(local_path))


def upload_file(local_path: str | Path, bucket: str, key: str) -> None:
    log.info("MinIO → %s/%s (%s)", bucket, key, Path(local_path).stat().st_size)
    _s3().upload_file(str(local_path), bucket, key)


def upload_bytes(data: bytes, bucket: str, key: str, content_type: str = "application/octet-stream") -> None:
    _s3().put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)


def upload_json(obj: dict, bucket: str, key: str) -> None:
    body = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
    upload_bytes(body, bucket, key, content_type="application/json")


def download_bytes(bucket: str, key: str) -> bytes:
    resp = _s3().get_object(Bucket=bucket, Key=key)
    return resp["Body"].read()


def download_json(bucket: str, key: str) -> dict:
    return json.loads(download_bytes(bucket, key))
