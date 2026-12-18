from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
import uuid as uuid_lib

from fastapi import HTTPException, status

from app.core.config import get_settings


class StorageBackend(ABC):
    @abstractmethod
    def save_pdf(self, data: bytes, *, document_uuid: str | None = None) -> str:
        """Save PDF bytes and return the private storage key."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Read bytes for a private storage key."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Return True if the storage key exists."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete a stored object (used only for hard cleanup on failed ingestion)."""


class LocalStorageBackend(StorageBackend):
    def __init__(self, base_dir: Path | None = None) -> None:
        settings = get_settings()
        self.base_dir = (base_dir or settings.resolved_storage_path).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        if not storage_key or ".." in Path(storage_key).parts or storage_key.startswith(("/", "\\")):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage key")
        target = (self.base_dir / storage_key).resolve()
        if not target.is_relative_to(self.base_dir):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")
        return target

    def save_pdf(self, data: bytes, *, document_uuid: str | None = None) -> str:
        now = datetime.now(timezone.utc)
        file_id = document_uuid or str(uuid_lib.uuid4())
        rel_path = Path(f"{now.year:04d}") / f"{now.month:02d}" / f"{file_id}.pdf"
        target = self._safe_resolve(rel_path.as_posix())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return rel_path.as_posix()

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._safe_resolve(storage_key)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file not found")
        return target.read_bytes()

    def resolve_local_path(self, storage_key: str) -> Path:
        target = self._safe_resolve(storage_key)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file not found")
        return target

    def exists(self, storage_key: str) -> bool:
        try:
            return self._safe_resolve(storage_key).is_file()
        except HTTPException:
            return False

    def delete(self, storage_key: str) -> None:
        target = self._safe_resolve(storage_key)
        if target.is_file():
            target.unlink()


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.STORAGE_BACKEND == "local":
        return LocalStorageBackend()
    raise RuntimeError(f"Unsupported STORAGE_BACKEND: {settings.STORAGE_BACKEND}")
