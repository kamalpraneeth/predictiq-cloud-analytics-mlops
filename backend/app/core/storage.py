"""Storage abstraction supporting local filesystem, S3-compatible endpoints, and AWS S3."""

from pathlib import Path
from typing import List, Protocol

from app.core.config import get_settings
from app.core.exceptions import StorageError
from app.core.logging import get_logger

logger = get_logger("predictiq.storage")


class StorageAdapter(Protocol):
    backend_name: str

    def save_bytes(self, key: str, data: bytes) -> str: ...
    def read_bytes(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...
    def list_keys(self, prefix: str = "") -> List[str]: ...
    def resolve_local_path(self, key: str) -> Path: ...


class LocalStorageAdapter:
    """Zero-cost local disk storage adapter with path-traversal protection."""

    backend_name = "local"

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        cleaned = key.lstrip("/\\").replace("\\", "/")
        target = (self.base_dir / cleaned).resolve()
        if target != self.base_dir and self.base_dir not in target.parents:
            raise StorageError(f"Unsafe storage path rejected: {key}")
        return target

    def save_bytes(self, key: str, data: bytes) -> str:
        path = self._safe_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def read_bytes(self, key: str) -> bytes:
        path = self._safe_path(key)
        if not path.exists():
            raise StorageError(f"Object not found in local storage: {key}")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self._safe_path(key).exists()

    def delete(self, key: str) -> None:
        path = self._safe_path(key)
        if path.exists() and path.is_file():
            path.unlink()

    def list_keys(self, prefix: str = "") -> List[str]:
        root = self._safe_path(prefix) if prefix else self.base_dir
        if not root.exists():
            return []
        return [
            p.relative_to(self.base_dir).as_posix()
            for p in root.rglob("*")
            if p.is_file()
        ]

    def resolve_local_path(self, key: str) -> Path:
        return self._safe_path(key)


class S3StorageAdapter:
    """Boto3 storage adapter supporting AWS S3 and S3-compatible services (MinIO/LocalStack)."""

    backend_name = "s3"

    def __init__(
        self,
        bucket: str,
        region: str,
        cache_dir: Path,
        endpoint_url: str = "",
        aws_access_key_id: str = "",
        aws_secret_access_key: str = "",
        force_path_style: bool = True,
    ) -> None:
        if not bucket:
            raise StorageError("AWS_S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        try:
            import boto3
            from botocore.config import Config as BotoConfig
        except ImportError as exc:
            raise StorageError("boto3 is required when STORAGE_BACKEND=s3.") from exc

        client_kwargs: dict = {"region_name": region}
        if endpoint_url:
            client_kwargs["endpoint_url"] = endpoint_url
        if aws_access_key_id and aws_secret_access_key:
            client_kwargs["aws_access_key_id"] = aws_access_key_id
            client_kwargs["aws_secret_access_key"] = aws_secret_access_key
        if force_path_style or endpoint_url:
            client_kwargs["config"] = BotoConfig(
                s3={"addressing_style": "path"},
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
            )

        self.bucket = bucket
        self.client = boto3.client("s3", **client_kwargs)
        self.local_cache = LocalStorageAdapter(cache_dir)

    def save_bytes(self, key: str, data: bytes) -> str:
        norm_key = key.lstrip("/").replace("\\", "/")
        try:
            self.client.put_object(Bucket=self.bucket, Key=norm_key, Body=data)
            self.local_cache.save_bytes(norm_key, data)
            return f"s3://{self.bucket}/{norm_key}"
        except Exception as exc:
            raise StorageError(f"Failed to upload '{norm_key}' to S3: {exc}") from exc

    def read_bytes(self, key: str) -> bytes:
        norm_key = key.lstrip("/").replace("\\", "/")
        try:
            resp = self.client.get_object(Bucket=self.bucket, Key=norm_key)
            data = resp["Body"].read()
            self.local_cache.save_bytes(norm_key, data)
            return data
        except Exception as exc:
            raise StorageError(f"Failed to read '{norm_key}' from S3: {exc}") from exc

    def exists(self, key: str) -> bool:
        norm_key = key.lstrip("/").replace("\\", "/")
        try:
            self.client.head_object(Bucket=self.bucket, Key=norm_key)
            return True
        except Exception:
            return False

    def delete(self, key: str) -> None:
        norm_key = key.lstrip("/").replace("\\", "/")
        try:
            self.client.delete_object(Bucket=self.bucket, Key=norm_key)
        except Exception as exc:
            logger.warning("Failed deleting S3 object %s: %s", norm_key, exc)
        self.local_cache.delete(norm_key)

    def list_keys(self, prefix: str = "") -> List[str]:
        norm_prefix = prefix.lstrip("/").replace("\\", "/")
        paginator = self.client.get_paginator("list_objects_v2")
        keys: List[str] = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=norm_prefix):
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return keys

    def resolve_local_path(self, key: str) -> Path:
        if not self.local_cache.exists(key):
            self.read_bytes(key)
        return self.local_cache.resolve_local_path(key)


def get_storage_adapter() -> StorageAdapter:
    settings = get_settings()
    endpoint = settings.AWS_S3_ENDPOINT_URL or settings.AWS_ENDPOINT_URL_S3
    if settings.STORAGE_BACKEND.lower() == "s3" and settings.AWS_S3_BUCKET:
        return S3StorageAdapter(
            bucket=settings.AWS_S3_BUCKET,
            region=settings.AWS_REGION,
            cache_dir=settings.data_dir_path / "_s3_cache",
            endpoint_url=endpoint,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            force_path_style=settings.S3_FORCE_PATH_STYLE,
        )
    return LocalStorageAdapter(settings.data_dir_path)
