import asyncio
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import BinaryIO, Protocol
import uuid

from fastapi import UploadFile

from app.core.config import settings


class StorageConfigurationError(RuntimeError):
    """Raised when the configured storage provider cannot be initialized."""


class StorageObjectNotFoundError(FileNotFoundError):
    """Raised when a storage key cannot be read from the active provider."""


@dataclass(frozen=True)
class StoredObject:
    body: BinaryIO
    content_length: int | None = None


class StorageProvider(Protocol):
    async def save_upload(
        self,
        upload_file: UploadFile,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> str:
        """Persist an upload and return its opaque storage key."""

    async def open_for_read(self, storage_key: str) -> StoredObject:
        """Open a stored object for streaming after authorization succeeds."""

    def create_presigned_download_url(
        self,
        storage_key: str,
        *,
        expires_in_seconds: int | None = None,
    ) -> str:
        """Create a private signed URL after caller-side authorization."""


def _safe_file_extension(filename: str | None) -> str:
    if not filename or "." not in filename:
        return "bin"
    suffix = filename.rsplit(".", 1)[-1].strip().lower()
    return suffix or "bin"


def _storage_key_for_upload(
    *,
    filename: str | None,
    tenant_id: uuid.UUID | None,
) -> str:
    object_name = f"{uuid.uuid4()}.{_safe_file_extension(filename)}"
    if tenant_id is None:
        return object_name
    return f"tenants/{tenant_id}/{object_name}"


def _validate_relative_storage_key(storage_key: str) -> None:
    path = Path(storage_key)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Invalid storage key.")
    if not storage_key or storage_key.endswith("/"):
        raise ValueError("Invalid storage key.")


class LocalStorageProvider:
    def __init__(self, *, root: str | Path | None = None) -> None:
        self.root = Path(root or settings.local_storage_dir)
        self.root.mkdir(parents=True, exist_ok=True)

    async def save_upload(
        self,
        upload_file: UploadFile,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> str:
        storage_key = _storage_key_for_upload(
            filename=upload_file.filename,
            tenant_id=tenant_id,
        )
        file_path = self.get_file_path(storage_key)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(upload_file.file, buffer)
        return storage_key

    def get_file_path(self, storage_key: str) -> Path:
        _validate_relative_storage_key(storage_key)
        root = self.root.resolve()
        path = (root / storage_key).resolve()
        if root != path and root not in path.parents:
            raise ValueError("Invalid storage key.")
        return path

    async def open_for_read(self, storage_key: str) -> StoredObject:
        try:
            file_path = self.get_file_path(storage_key)
        except ValueError as exc:
            raise StorageObjectNotFoundError("File not found.") from exc
        if not file_path.exists() or not file_path.is_file():
            raise StorageObjectNotFoundError("File not found.")
        return StoredObject(
            body=open(file_path, "rb"),
            content_length=file_path.stat().st_size,
        )

    def create_presigned_download_url(
        self,
        storage_key: str,
        *,
        expires_in_seconds: int | None = None,
    ) -> str:
        raise StorageConfigurationError(
            "Local storage does not support signed download URLs.",
        )


class ObjectStorageProvider:
    """S3-compatible object storage provider.

    Objects remain private. Callers must validate tenant/resource ownership
    before reading objects or creating signed URLs.
    """

    def __init__(
        self,
        *,
        bucket: str | None = None,
        region: str | None = None,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        session_token: str | None = None,
        key_prefix: str | None = None,
        client: object | None = None,
    ) -> None:
        self.bucket = bucket or settings.object_storage_bucket
        if not self.bucket:
            raise StorageConfigurationError(
                "OBJECT_STORAGE_BUCKET is required for object storage.",
            )

        self.key_prefix = (key_prefix if key_prefix is not None else settings.object_storage_key_prefix).strip("/")
        if client is not None:
            self.client = client
            self._run_client_calls_in_thread = False
            return

        try:
            import boto3
        except ImportError as exc:
            raise StorageConfigurationError(
                "boto3 is required when STORAGE_PROVIDER=object.",
            ) from exc

        client_kwargs: dict[str, str] = {}
        selected_region = region or settings.object_storage_region
        selected_endpoint = endpoint_url or settings.object_storage_endpoint_url
        selected_access_key = access_key_id or settings.object_storage_access_key_id
        selected_secret_key = (
            secret_access_key or settings.object_storage_secret_access_key
        )
        selected_session_token = (
            session_token or settings.object_storage_session_token
        )
        if selected_region:
            client_kwargs["region_name"] = selected_region
        if selected_endpoint:
            client_kwargs["endpoint_url"] = selected_endpoint
        if selected_access_key:
            client_kwargs["aws_access_key_id"] = selected_access_key
        if selected_secret_key:
            client_kwargs["aws_secret_access_key"] = selected_secret_key
        if selected_session_token:
            client_kwargs["aws_session_token"] = selected_session_token
        self.client = boto3.client("s3", **client_kwargs)
        self._run_client_calls_in_thread = True

    def _object_key(self, storage_key: str) -> str:
        _validate_relative_storage_key(storage_key)
        if not self.key_prefix:
            return storage_key
        return f"{self.key_prefix}/{storage_key}"

    async def save_upload(
        self,
        upload_file: UploadFile,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> str:
        storage_key = _storage_key_for_upload(
            filename=upload_file.filename,
            tenant_id=tenant_id,
        )
        object_key = self._object_key(storage_key)
        extra_args = {
            "ContentType": upload_file.content_type
            or "application/octet-stream",
        }
        if self._run_client_calls_in_thread:
            await asyncio.to_thread(
                self.client.upload_fileobj,
                upload_file.file,
                self.bucket,
                object_key,
                ExtraArgs=extra_args,
            )
        else:
            self.client.upload_fileobj(
                upload_file.file,
                self.bucket,
                object_key,
                ExtraArgs=extra_args,
            )
        return storage_key

    async def open_for_read(self, storage_key: str) -> StoredObject:
        object_key = self._object_key(storage_key)
        try:
            if self._run_client_calls_in_thread:
                response = await asyncio.to_thread(
                    self.client.get_object,
                    Bucket=self.bucket,
                    Key=object_key,
                )
            else:
                response = self.client.get_object(
                    Bucket=self.bucket,
                    Key=object_key,
                )
        except Exception as exc:
            if _is_object_not_found(exc):
                raise StorageObjectNotFoundError("File not found.") from exc
            raise

        return StoredObject(
            body=response["Body"],
            content_length=response.get("ContentLength"),
        )

    def create_presigned_download_url(
        self,
        storage_key: str,
        *,
        expires_in_seconds: int | None = None,
    ) -> str:
        object_key = self._object_key(storage_key)
        return self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": object_key,
            },
            ExpiresIn=expires_in_seconds
            or settings.object_storage_presign_expiry_seconds,
        )


def _is_object_not_found(exc: Exception) -> bool:
    error_response = getattr(exc, "response", None)
    if not isinstance(error_response, dict):
        return False
    error = error_response.get("Error", {})
    code = str(error.get("Code", ""))
    return code in {"NoSuchKey", "NoSuchBucket", "404", "NotFound"}


class StorageService:
    def __init__(self, provider: StorageProvider | None = None) -> None:
        self.provider = provider or build_storage_provider()

    async def save_upload(
        self,
        upload_file: UploadFile,
        *,
        tenant_id: uuid.UUID | None = None,
    ) -> str:
        return await self.provider.save_upload(upload_file, tenant_id=tenant_id)

    async def open_for_read(self, storage_key: str) -> StoredObject:
        return await self.provider.open_for_read(storage_key)

    def create_presigned_download_url(
        self,
        storage_key: str,
        *,
        expires_in_seconds: int | None = None,
    ) -> str:
        return self.provider.create_presigned_download_url(
            storage_key,
            expires_in_seconds=expires_in_seconds,
        )


def build_storage_provider() -> StorageProvider:
    provider_name = settings.storage_provider.strip().lower()
    if provider_name == "local":
        return LocalStorageProvider()
    if provider_name in {"object", "s3"}:
        return ObjectStorageProvider()
    raise StorageConfigurationError(
        f"Unsupported storage provider: {settings.storage_provider}",
    )


def iter_stored_object(stored_object: StoredObject) -> Iterator[bytes]:
    try:
        while chunk := stored_object.body.read(1024 * 1024):
            yield chunk
    finally:
        stored_object.body.close()
