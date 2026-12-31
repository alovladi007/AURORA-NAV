"""Local and S3 object storage for simulation results, exports and model artifacts."""
import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from typing import Any, BinaryIO, Dict, Optional, Union
from uuid import uuid4

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class StorageConfig:
    """Configuration for storage backends."""

    # Backend type: "local", "s3", "azure", "gcs"
    backend: str = "local"

    # Local storage
    local_path: str = "/tmp/aurora-nav-storage"

    # S3
    s3_bucket: Optional[str] = None
    s3_region: Optional[str] = None
    s3_access_key: Optional[str] = None
    s3_secret_key: Optional[str] = None
    s3_endpoint_url: Optional[str] = None  # For MinIO or compatible

    # Azure Blob
    azure_connection_string: Optional[str] = None
    azure_container: Optional[str] = None

    # GCS
    gcs_bucket: Optional[str] = None
    gcs_credentials_path: Optional[str] = None


class StorageBackend(ABC):
    """Abstract base class for storage backends."""

    @abstractmethod
    def upload(
        self,
        key: str,
        data: Union[bytes, str, BinaryIO],
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, str]] = None
    ) -> str:
        """Upload data and return URL/path."""
        pass

    @abstractmethod
    def download(self, key: str) -> bytes:
        """Download and return file contents."""
        pass

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete a file. Returns True if successful."""
        pass

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check if a file exists."""
        pass

    @abstractmethod
    def get_url(self, key: str, expires_in: int = 3600) -> str:
        """Get a URL for the file (may be presigned for cloud storage)."""
        pass

    @abstractmethod
    def list_files(self, prefix: str = "") -> list:
        """List files with given prefix."""
        pass


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage backend."""

    def __init__(self, base_path: str):
        self.configured_path = Path(base_path)
        self.base_path = Path(base_path).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _get_full_path(self, key: str) -> Path:
        """Resolve a storage key without crossing the root or following symlinks."""
        candidate = self.base_path / key
        if not candidate.is_relative_to(self.base_path) or candidate.resolve() != candidate:
            raise ValueError("Invalid local storage path")
        return candidate

    def upload(
        self,
        key: str,
        data: Union[bytes, str, BinaryIO],
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, str]] = None
    ) -> str:
        """Upload data to local filesystem."""
        full_path = self._get_full_path(key)
        full_path.parent.mkdir(parents=True, exist_ok=True)

        if isinstance(data, str):
            data = data.encode("utf-8")
        elif hasattr(data, "read"):
            data = data.read()

        # A training ID can be polled while a large checkpoint is being written.
        # Publish with one rename so readers only see the complete object.
        temp = NamedTemporaryFile(dir=full_path.parent, delete=False)
        staged = Path(temp.name)
        try:
            with temp:
                temp.write(data)
            staged.replace(full_path)
        finally:
            staged.unlink(missing_ok=True)

        # Store metadata if provided
        if metadata:
            meta_path = full_path.with_suffix(full_path.suffix + ".meta")
            with open(meta_path, "w") as f:
                json.dump(metadata, f)

        logger.info(f"Stored file locally: {key}")
        return str(full_path)

    def download(self, key: str) -> bytes:
        """Download file from local filesystem."""
        full_path = self._get_full_path(key)
        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {key}")

        with open(full_path, "rb") as f:
            return f.read()

    def delete(self, key: str) -> bool:
        """Delete a file from local filesystem."""
        full_path = self._get_full_path(key)
        try:
            if full_path.exists():
                full_path.unlink()
                # Also delete metadata file if exists
                meta_path = full_path.with_suffix(full_path.suffix + ".meta")
                if meta_path.exists():
                    meta_path.unlink()
                return True
            return False
        except Exception as e:
            logger.error(f"Error deleting file {key}: {e}")
            return False

    def exists(self, key: str) -> bool:
        """Check if file exists locally."""
        return self._get_full_path(key).exists()

    def get_url(self, key: str, expires_in: int = 3600) -> str:
        """Get local file path (no URL for local storage)."""
        return str(self._get_full_path(key))

    def list_files(self, prefix: str = "") -> list:
        """List files with given prefix."""
        search_path = self._get_full_path(prefix)
        if not search_path.exists():
            return []

        files = []
        for path in search_path.rglob("*"):
            if path.is_file() and not path.suffix == ".meta":
                rel_path = path.relative_to(self.base_path)
                files.append(str(rel_path))

        return files


class S3StorageBackend(StorageBackend):
    """AWS S3 storage backend."""

    def __init__(self, config: StorageConfig):
        try:
            import boto3
            from botocore.config import Config

            self.s3_config = Config(
                signature_version='s3v4',
                retries={'max_attempts': 3, 'mode': 'standard'}
            )

            if config.s3_access_key and config.s3_secret_key:
                self.client = boto3.client(
                    's3',
                    aws_access_key_id=config.s3_access_key,
                    aws_secret_access_key=config.s3_secret_key,
                    region_name=config.s3_region,
                    endpoint_url=config.s3_endpoint_url,
                    config=self.s3_config
                )
            else:
                # Use default credentials (IAM role, env vars, etc.)
                self.client = boto3.client(
                    's3',
                    region_name=config.s3_region,
                    endpoint_url=config.s3_endpoint_url,
                    config=self.s3_config
                )

            self.bucket = config.s3_bucket
            self.region = config.s3_region

        except ImportError:
            raise ImportError("boto3 required for S3 storage. Install with: pip install boto3")

    def upload(
        self,
        key: str,
        data: Union[bytes, str, BinaryIO],
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, str]] = None
    ) -> str:
        """Upload to S3."""
        if isinstance(data, str):
            data = data.encode("utf-8")

        extra_args = {"ContentType": content_type}
        if metadata:
            extra_args["Metadata"] = metadata

        if hasattr(data, "read"):
            self.client.upload_fileobj(data, self.bucket, key, ExtraArgs=extra_args)
        else:
            from io import BytesIO
            self.client.upload_fileobj(BytesIO(data), self.bucket, key, ExtraArgs=extra_args)

        logger.info(f"Uploaded to S3: s3://{self.bucket}/{key}")
        return f"s3://{self.bucket}/{key}"

    def download(self, key: str) -> bytes:
        """Download from S3."""
        from io import BytesIO

        buffer = BytesIO()
        self.client.download_fileobj(self.bucket, key, buffer)
        return buffer.getvalue()

    def delete(self, key: str) -> bool:
        """Delete from S3."""
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
            return True
        except Exception as e:
            logger.error(f"Error deleting S3 object {key}: {e}")
            return False

    def exists(self, key: str) -> bool:
        """Check if object exists in S3."""
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def get_url(self, key: str, expires_in: int = 3600) -> str:
        """Generate presigned URL for S3 object."""
        return self.client.generate_presigned_url(
            'get_object',
            Params={'Bucket': self.bucket, 'Key': key},
            ExpiresIn=expires_in
        )

    def list_files(self, prefix: str = "") -> list:
        """List objects in S3 with given prefix."""
        files = []
        paginator = self.client.get_paginator('list_objects_v2')

        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get('Contents', []):
                files.append(obj['Key'])

        return files


class StorageService:
    """
    High-level storage service for AURORA-NAV.

    Provides a unified interface for storing and retrieving:
    - Simulation results
    - ML models
    - Exported data
    - Mission data
    """

    def __init__(self, backend: StorageBackend):
        self.backend = backend

    def _location_key(self, location: str) -> str:
        """Accept keys and older backend upload receipts without losing path components."""
        if not location or "\\" in location or ".." in PurePosixPath(location).parts:
            raise ValueError("Invalid storage location")
        if location.startswith("s3://"):
            bucket, _, key = location[5:].partition("/")
            if not isinstance(self.backend, S3StorageBackend) or bucket != self.backend.bucket:
                raise ValueError("Unexpected storage bucket")
        elif isinstance(self.backend, LocalStorageBackend):
            # Older workers persisted e.g. ./uploads/results/... or /data/results/...
            # New workers persist results/... so containers may mount at different roots.
            path = Path(location)
            if path.is_relative_to(self.backend.configured_path):
                key = path.relative_to(self.backend.configured_path).as_posix()
            elif path.is_relative_to(self.backend.base_path):
                key = path.relative_to(self.backend.base_path).as_posix()
            else:
                key = path.as_posix()
        else:
            key = location
        path = PurePosixPath(key)
        if not path.parts or path.is_absolute() or "://" in key or key != path.as_posix():
            raise ValueError("Invalid storage key")
        return key

    def store_simulation_results(
        self,
        simulation_run_id: int,
        results: Dict[str, Any],
        format: str = "json"
    ) -> str:
        """
        Store simulation results.

        Returns a portable object key, independent of worker mount path.
        """
        key = f"results/simulations/{simulation_run_id}/{uuid4().hex}.{format}"

        if format == "json":
            from app.sim.export import export_to_json

            data = export_to_json(results, pretty=False)
            content_type = "application/json"
        else:
            data = str(results)
            content_type = "text/plain"

        metadata = {
            "simulation_run_id": str(simulation_run_id),
            "created_at": datetime.utcnow().isoformat(),
            "format": format
        }

        self.backend.upload(key, data, content_type, metadata)
        return key

    def get_simulation_results(
        self, location: str, *, simulation_run_id: int | None = None
    ) -> Dict[str, Any]:
        """Read a JSON object, optionally requiring it to belong to the authorized run."""
        key = self._location_key(location)
        if simulation_run_id is not None:
            expected = rf"results/simulations/{simulation_run_id}/[\w.-]+\.json"
            legacy_mc = rf"results/mc_run_{simulation_run_id}_\d{{8}}_\d{{6}}\.json"
            if not (re.fullmatch(expected, key) or re.fullmatch(legacy_mc, key)):
                raise ValueError("Stored results do not belong to this run")

        # Some legacy numerical outputs used NaN or Infinity for undefined values.
        data = json.loads(self.backend.download(key), parse_constant=lambda _: None)
        if not isinstance(data, dict):
            raise ValueError("Invalid simulation results")
        return data

    def store_ml_model(
        self,
        model_type: str,
        org_id: int,
        model_data: bytes,
        metadata: Dict[str, Any]
    ) -> str:
        """Store a trained ML model."""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        key = f"models/{org_id}/{model_type}/{timestamp}"

        return self.backend.upload(
            key,
            model_data,
            "application/octet-stream",
            {k: str(v) for k, v in metadata.items()}
        )

    def get_ml_model(self, location: str) -> bytes:
        """Retrieve ML model from storage."""
        return self.backend.download(self._location_key(location))

    def store_export(
        self,
        export_type: str,
        resource_id: int,
        data: bytes,
        format: str
    ) -> str:
        """Store exported data (CSV, HDF5, etc.)."""
        key = f"exports/{export_type}/{resource_id}/{uuid4().hex}.{format}"

        content_type_map = {
            "csv": "text/csv",
            "json": "application/json",
            "hdf5": "application/x-hdf5",
            "h5": "application/x-hdf5",
            "mat": "application/x-matlab-data",
        }

        self.backend.upload(
            key,
            data,
            content_type_map.get(format, "application/octet-stream")
        )
        return key

    def get_simulation_export(self, location: str, run_id: int, extension: str) -> bytes:
        """Only retrieve the worker's artifact within the requested run's namespace."""
        key = self._location_key(location)
        expected = rf"exports/simulation/{run_id}/[a-f0-9]{{32}}\.{re.escape(extension)}"
        if not re.fullmatch(expected, key):
            raise ValueError("Invalid simulation export")
        return self.backend.download(key)

    def get_download_url(self, location: str, expires_in: int = 3600) -> str:
        """Get a download URL for a stored file."""
        return self.backend.get_url(self._location_key(location), expires_in)

    def delete_file(self, location: str) -> bool:
        """Delete a file from storage."""
        return self.backend.delete(self._location_key(location))

    def list_simulation_results(self, simulation_run_id: int) -> list:
        """List all results for a simulation run."""
        prefix = f"results/simulations/{simulation_run_id}/"
        return self.backend.list_files(prefix)

    def cleanup_old_files(self, prefix: str, older_than_days: int = 30) -> int:
        """
        Clean up files older than specified days.

        Returns number of files deleted.
        """
        # This is a basic implementation - in production you'd check file metadata
        files = self.backend.list_files(prefix)
        # For now, just return 0 - actual implementation would check timestamps
        return 0


# Global storage service instance
_storage_service: Optional[StorageService] = None


def get_storage_config() -> StorageConfig:
    """Get storage configuration from environment/settings."""
    return StorageConfig(
        backend=getattr(settings, "STORAGE_BACKEND", "local"),
        local_path=getattr(settings, "UPLOAD_DIR", "/tmp/aurora-nav-storage"),
        s3_bucket=getattr(settings, "S3_BUCKET", None),
        s3_region=getattr(settings, "S3_REGION", None),
        s3_access_key=getattr(settings, "S3_ACCESS_KEY", None),
        s3_secret_key=getattr(settings, "S3_SECRET_KEY", None),
        s3_endpoint_url=getattr(settings, "S3_ENDPOINT_URL", None),
    )


def get_storage_service() -> StorageService:
    """Get or create the storage service singleton."""
    global _storage_service

    if _storage_service is None:
        config = get_storage_config()

        if config.backend == "s3":
            backend = S3StorageBackend(config)
        else:
            backend = LocalStorageBackend(config.local_path)

        _storage_service = StorageService(backend)

    return _storage_service


def init_storage_service(config: Optional[StorageConfig] = None) -> StorageService:
    """Initialize storage service with custom config."""
    global _storage_service

    if config is None:
        config = get_storage_config()

    if config.backend == "s3":
        backend = S3StorageBackend(config)
    else:
        backend = LocalStorageBackend(config.local_path)

    _storage_service = StorageService(backend)
    return _storage_service
