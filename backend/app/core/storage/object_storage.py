from abc import ABC, abstractmethod


class ObjectStorageRepository(ABC):
    """Abstract contract for binary object storage (e.g., Supabase Storage)."""

    @abstractmethod
    async def upload_pdf(
        self,
        *,
        storage_path: str,
        content: bytes,
        content_type: str = "application/pdf",
    ) -> str:
        """Upload PDF bytes to storage and return the stored object path."""
        ...

    @abstractmethod
    async def download_pdf(self, *, storage_path: str) -> bytes:
        """Download PDF bytes from storage."""
        ...

    @abstractmethod
    async def delete_pdf(self, *, storage_path: str) -> None:
        """Remove a stored PDF from storage."""
        ...

    @abstractmethod
    async def create_signed_download_url(
        self,
        *,
        storage_path: str,
        expires_in_seconds: int = 3600,
    ) -> str:
        """Generate a temporary signed URL for downloading the PDF."""
        ...