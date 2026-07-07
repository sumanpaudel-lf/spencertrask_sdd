from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FUP_", env_file=".env", extra="ignore")

    aws_region: str = "us-east-1"
    s3_bucket: str = "st3-file-upload"
    dynamo_table: str = "file-assets"

    # Local/dev overrides. On real AWS these stay None and boto3 uses standard endpoints
    # + the ambient credential chain (task role). Set them to point at MinIO / dynamodb-local.
    s3_endpoint_url: str | None = None
    dynamo_endpoint_url: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None

    # Auto-create the bucket + table on startup (local convenience; no-op on provisioned AWS).
    bootstrap_resources: bool = False

    # Admin temp key (MVP auth). When set, every /files endpoint requires a matching
    # `X-Admin-Key` header. When empty (dev), the gate is open and main logs a warning.
    admin_key: str = ""

    # Guardrails enforced at upload time.
    max_upload_bytes: int = 50 * 1024 * 1024  # 50 MB

    # MIME allow-list. Executable types are intentionally excluded.
    allowed_mimes: frozenset[str] = frozenset(
        {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "image/png",
            "image/jpeg",
            "text/plain",
            "text/markdown",
            "application/zip",
            "audio/mpeg",
            "audio/wav",
        }
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
