from __future__ import annotations

from io import BytesIO
from uuid import uuid4

import pytest

from app.services.storage import (
    LocalStorageProvider,
    ObjectStorageProvider,
    StorageConfigurationError,
    StorageObjectNotFoundError,
    StorageService,
)


class UploadStub:
    def __init__(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str = "text/plain",
    ) -> None:
        self.filename = filename
        self.content_type = content_type
        self.file = BytesIO(content)


class FakeObjectStorageClient:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, dict[str, str]]] = {}
        self.presigned_requests: list[dict[str, object]] = []

    def upload_fileobj(
        self,
        fileobj: BytesIO,
        bucket: str,
        key: str,
        *,
        ExtraArgs: dict[str, str],
    ) -> None:
        self.objects[(bucket, key)] = (fileobj.read(), ExtraArgs)

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        try:
            content, _ = self.objects[(Bucket, Key)]
        except KeyError as exc:
            raise FakeObjectNotFoundError from exc
        return {
            "Body": BytesIO(content),
            "ContentLength": len(content),
        }

    def generate_presigned_url(
        self,
        client_method: str,
        *,
        Params: dict[str, str],
        ExpiresIn: int,
    ) -> str:
        self.presigned_requests.append(
            {
                "client_method": client_method,
                "params": Params,
                "expires_in": ExpiresIn,
            }
        )
        return f"https://objects.example/{Params['Bucket']}/{Params['Key']}"


class FakeObjectNotFoundError(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


@pytest.mark.asyncio
async def test_local_storage_provider_preserves_tenant_prefixed_keys(
    tmp_path,
) -> None:
    tenant_id = uuid4()
    provider = LocalStorageProvider(root=tmp_path)
    service = StorageService(provider)

    storage_key = await service.save_upload(
        UploadStub(filename="evidence.txt", content=b"hello"),
        tenant_id=tenant_id,
    )

    assert storage_key.startswith(f"tenants/{tenant_id}/")
    stored_object = await service.open_for_read(storage_key)
    try:
        assert stored_object.body.read() == b"hello"
        assert stored_object.content_length == 5
    finally:
        stored_object.body.close()


@pytest.mark.asyncio
async def test_local_storage_provider_rejects_path_traversal(tmp_path) -> None:
    provider = LocalStorageProvider(root=tmp_path)

    with pytest.raises(StorageObjectNotFoundError):
        await provider.open_for_read("../secret.txt")


@pytest.mark.asyncio
async def test_object_storage_provider_uses_private_tenant_key_prefix() -> None:
    tenant_id = uuid4()
    client = FakeObjectStorageClient()
    provider = ObjectStorageProvider(
        bucket="supportops-attachments",
        key_prefix="prod/uploads",
        client=client,
    )

    storage_key = await provider.save_upload(
        UploadStub(
            filename="proof.png",
            content=b"image-bytes",
            content_type="image/png",
        ),
        tenant_id=tenant_id,
    )

    assert storage_key.startswith(f"tenants/{tenant_id}/")
    object_key = f"prod/uploads/{storage_key}"
    assert client.objects[
        ("supportops-attachments", object_key)
    ] == (b"image-bytes", {"ContentType": "image/png"})

    stored_object = await provider.open_for_read(storage_key)
    try:
        assert stored_object.body.read() == b"image-bytes"
        assert stored_object.content_length == len(b"image-bytes")
    finally:
        stored_object.body.close()


def test_object_storage_provider_requires_bucket() -> None:
    with pytest.raises(StorageConfigurationError):
        ObjectStorageProvider(bucket="", client=FakeObjectStorageClient())


def test_object_storage_presigned_url_uses_configured_private_key() -> None:
    client = FakeObjectStorageClient()
    provider = ObjectStorageProvider(
        bucket="supportops-attachments",
        key_prefix="tenant-files",
        client=client,
    )

    url = provider.create_presigned_download_url(
        "tenants/example/file.txt",
        expires_in_seconds=60,
    )

    assert url == (
        "https://objects.example/supportops-attachments/"
        "tenant-files/tenants/example/file.txt"
    )
    assert client.presigned_requests == [
        {
            "client_method": "get_object",
            "params": {
                "Bucket": "supportops-attachments",
                "Key": "tenant-files/tenants/example/file.txt",
            },
            "expires_in": 60,
        }
    ]
