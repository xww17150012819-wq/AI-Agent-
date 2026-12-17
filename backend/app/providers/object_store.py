import io
from pathlib import Path
from typing import BinaryIO

from app.core.config import settings


class FileObjectStore:
    def put(self, object_name: str, stream: BinaryIO, size: int, content_type: str) -> str:
        path = Path(settings.file_storage_path) / object_name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as target:
            while chunk := stream.read(1024 * 1024):
                target.write(chunk)
        return str(path)

    def delete(self, uri: str) -> None:
        Path(uri).unlink(missing_ok=True)

    def local_path(self, uri: str) -> Path:
        return Path(uri)


class MinioObjectStore:
    def __init__(self) -> None:
        from minio import Minio
        self.client = Minio(settings.minio_endpoint, access_key=settings.minio_access_key,
                            secret_key=settings.minio_secret_key, secure=settings.minio_secure)
        if not self.client.bucket_exists(settings.minio_bucket):
            self.client.make_bucket(settings.minio_bucket)

    def put(self, object_name: str, stream: BinaryIO, size: int, content_type: str) -> str:
        self.client.put_object(settings.minio_bucket, object_name, stream, size, content_type=content_type)
        return f"minio://{settings.minio_bucket}/{object_name}"

    def delete(self, uri: str) -> None:
        bucket, object_name = uri.removeprefix("minio://").split("/", 1)
        self.client.remove_object(bucket, object_name)

    def local_path(self, uri: str) -> Path:
        bucket, object_name = uri.removeprefix("minio://").split("/", 1)
        temp = Path(settings.file_storage_path) / "cache" / object_name
        temp.parent.mkdir(parents=True, exist_ok=True)
        self.client.fget_object(bucket, object_name, str(temp))
        return temp


def get_object_store():
    return MinioObjectStore() if settings.object_store == "minio" else FileObjectStore()

