"""Object storage adapter (S3-compatible, document 03 §4.3).

Real boto3 client against MinIO in dev and any S3-compatible host in prod.
Callers must tolerate unavailability (e.g. store not running): `put_bytes`
returns None on failure and the caller falls back to inline storage.
"""

from __future__ import annotations

import hashlib
import io
import uuid
from typing import Any

from app.config import settings


class ObjectStore:
    def __init__(self) -> None:
        self._client: Any | None = None

    def _ensure_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        try:
            import boto3
            from botocore.client import Config as BotoConfig

            self._client = boto3.client(
                "s3",
                endpoint_url=settings.object_store_endpoint,
                aws_access_key_id=settings.object_store_access_key,
                aws_secret_access_key=settings.object_store_secret_key,
                region_name=settings.object_store_region,
                config=BotoConfig(signature_version="s3v4"),
            )
            return self._client
        except Exception:  # noqa: BLE001 - object storage is optional at dev time
            return None

    async def put_bytes(self, data: bytes, content_type: str = "application/octet-stream") -> str | None:
        """Upload bytes; returns the object key, or None on failure."""
        client = self._ensure_client()
        if client is None:
            return None
        key = f"artifacts/{uuid.uuid4().hex}"
        try:
            client.put_object(
                Bucket=settings.object_store_bucket,
                Key=key,
                Body=io.BytesIO(data),
                ContentType=content_type,
            )
            return key
        except Exception:  # noqa: BLE001 - degraded gracefully
            return None

    async def get_bytes(self, key: str) -> bytes | None:
        client = self._ensure_client()
        if client is None:
            return None
        try:
            resp = client.get_object(Bucket=settings.object_store_bucket, Key=key)
            return resp["Body"].read()
        except Exception:  # noqa: BLE001
            return None

    def sha256(self, data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()


object_store = ObjectStore()
