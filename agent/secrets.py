"""Secure secret loading via Google Cloud Secret Manager with env fallback (no hardcoded keys)."""

import os
from typing import Optional

from google.cloud import secretmanager
from .observability import logger


def get_secret(secret_id: str, project_id: Optional[str] = None, version: str = "latest") -> Optional[str]:
    """Fetch a secret from Google Cloud Secret Manager, falling back to environment variables locally.

    Args:
        secret_id: Name of the secret in Secret Manager (and matching env var name).
        project_id: GCP project ID; defaults to GOOGLE_CLOUD_PROJECT env var.
        version: Secret version to access (default: 'latest').

    Returns:
        The secret string value if found, or None if unavailable.
    """
    env_val = os.getenv(secret_id)
    if env_val:
        return env_val

    resolved_project = project_id or os.getenv("GOOGLE_CLOUD_PROJECT")
    if not resolved_project:
        logger.warning(
            "Secret lookup skipped: GOOGLE_CLOUD_PROJECT not set",
            extra={"structured_data": {"secret_id": secret_id}},
        )
        return None

    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{resolved_project}/secrets/{secret_id}/versions/{version}"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as exc:
        logger.error(
            "Failed to retrieve secret from Secret Manager",
            extra={"structured_data": {"secret_id": secret_id, "error": str(exc)}},
        )
        return None
