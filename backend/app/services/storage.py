from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from supabase import Client, ClientOptions, create_client

from app.core.config import settings


class StorageError(RuntimeError):
    """Raised when an object storage operation fails."""


def get_storage_client() -> Client:
    """Return a server-side Supabase client for private bucket operations.

    Only call this after user authorization has been verified via RLS.
    """
    options = ClientOptions(auto_refresh_token=False, persist_session=False)
    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
        options=options,
    )


def build_storage_key(
    project_id: UUID,
    dataset_id: UUID,
    filename: str,
    version_no: int | None = None,
    forced_ext: str | None = None,
) -> str:
    """Build an unguessable storage key without exposing raw user filenames."""
    raw_ext = forced_ext if forced_ext is not None else Path(filename).suffix.lower()
    safe_ext = raw_ext if raw_ext.startswith(".") else (f".{raw_ext}" if raw_ext else "")
    prefix = f"v{version_no}" if version_no is not None else "raw"
    return f"projects/{project_id}/datasets/{dataset_id}/{prefix}/{uuid4()}{safe_ext}"


def upload_bytes(
    storage_client: Client,
    storage_key: str,
    data: bytes,
    content_type: str = "application/octet-stream",
    bucket: str | None = None,
) -> str:
    """Upload raw bytes to the private bucket and return the storage key."""
    target_bucket = bucket or settings.storage_bucket
    try:
        storage_client.storage.from_(target_bucket).upload(
            path=storage_key,
            file=data,
            file_options={"content-type": content_type},
        )
    except Exception as exc:
        raise StorageError(f"Failed to upload object '{storage_key}': {exc}") from exc
    return storage_key


def download_bytes(
    storage_client: Client,
    storage_key: str,
    bucket: str | None = None,
) -> bytes:
    """Download object bytes from the private bucket."""
    target_bucket = bucket or settings.storage_bucket
    try:
        data = storage_client.storage.from_(target_bucket).download(storage_key)
    except Exception as exc:
        raise StorageError(f"Failed to download object '{storage_key}': {exc}") from exc
    if not isinstance(data, (bytes, bytearray)):
        raise StorageError(f"Unexpected download payload type for '{storage_key}'.")
    return bytes(data)


def create_signed_download_url(
    storage_client: Client,
    storage_key: str,
    expires_in: int = 300,
    download_filename: str | None = None,
    bucket: str | None = None,
) -> str:
    """Generate a short-lived signed URL for an authorized file download."""
    target_bucket = bucket or settings.storage_bucket
    options = {"download": download_filename} if download_filename else None
    try:
        res = storage_client.storage.from_(target_bucket).create_signed_url(
            path=storage_key,
            expires_in=expires_in,
            options=options,
        )
    except Exception as exc:
        raise StorageError(
            f"Failed to create signed URL for '{storage_key}': {exc}"
        ) from exc

    signed_url = None
    if isinstance(res, dict):
        signed_url = res.get("signedURL") or res.get("signedUrl") or res.get("signed_url")
    if not signed_url:
        raise StorageError("Storage did not return a signed URL.")
    return str(signed_url)


def delete_object(
    storage_client: Client,
    storage_key: str,
    bucket: str | None = None,
) -> None:
    """Best-effort object removal used to clean up after failed DB inserts."""
    target_bucket = bucket or settings.storage_bucket
    try:
        storage_client.storage.from_(target_bucket).remove([storage_key])
    except Exception:
        pass
