from urllib.parse import quote
from uuid import UUID

import httpx

from app.settings import Settings

BUCKET_NAME = "assessment-images"
IMAGE_MEDIA_TYPES = {"image/jpeg": "jpg", "image/png": "png"}
STORAGE_TIMEOUT_SECONDS = 15.0


class StorageConfigurationError(RuntimeError):
    """Raised when required server-side Supabase settings are absent."""


class AssessmentOwnershipError(RuntimeError):
    """Raised when an assessment is not owned by the verified caller."""


class StorageAdapter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _base_url(self) -> str:
        if self._settings.supabase_url is None:
            raise StorageConfigurationError("SUPABASE_URL is required for image storage.")
        return str(self._settings.supabase_url).rstrip("/")

    def _anon_key(self) -> str:
        if self._settings.supabase_anon_key is None:
            raise StorageConfigurationError("SUPABASE_ANON_KEY is required for image upload.")
        return self._settings.supabase_anon_key.get_secret_value()

    def _service_role_key(self) -> str:
        if self._settings.supabase_service_role_key is None:
            raise StorageConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY is required for controlled image deletion."
            )
        return self._settings.supabase_service_role_key.get_secret_value()

    @staticmethod
    def _object_path(
        user_id: UUID,
        assessment_id: UUID,
        perspective: str,
        media_type: str,
    ) -> str:
        if perspective not in {"front", "side"} or media_type not in IMAGE_MEDIA_TYPES:
            raise ValueError("Only front/side JPEG or PNG assessment images are supported.")
        extension = IMAGE_MEDIA_TYPES[media_type]
        return f"{user_id}/{assessment_id}/{perspective}.{extension}"

    async def upload_image(
        self,
        *,
        verified_owner_id: UUID,
        assessment_id: UUID,
        perspective: str,
        media_type: str,
        content: bytes,
        validated_access_token: str,
    ) -> str:
        if not content or len(content) > self._settings.max_image_bytes:
            raise ValueError(
                "Image content must be non-empty and within the configured size limit."
            )
        if not validated_access_token.strip():
            raise ValueError("A validated Supabase access token is required.")
        object_path = self._object_path(verified_owner_id, assessment_id, perspective, media_type)
        url = f"{self._base_url()}/storage/v1/object/{BUCKET_NAME}/{object_path}"
        async with httpx.AsyncClient(timeout=STORAGE_TIMEOUT_SECONDS) as client:
            response = await client.post(
                url,
                content=content,
                headers={
                    "Authorization": f"Bearer {validated_access_token}",
                    "apikey": self._anon_key(),
                    "Content-Type": media_type,
                    "x-upsert": "false",
                },
            )
            response.raise_for_status()
        return object_path

    async def delete_assessment_images(
        self,
        *,
        verified_owner_id: UUID,
        assessment_id: UUID,
    ) -> None:
        base_url = self._base_url()
        service_key = self._service_role_key()
        headers = {
            "Authorization": f"Bearer {service_key}",
            "apikey": service_key,
        }

        async with httpx.AsyncClient(timeout=STORAGE_TIMEOUT_SECONDS) as client:
            paths_response = await client.post(
                f"{base_url}/rest/v1/rpc/get_assessment_image_paths_for_owner",
                json={
                    "p_user_id": str(verified_owner_id),
                    "p_assessment_id": str(assessment_id),
                },
                headers=headers,
            )
            paths_response.raise_for_status()
            image_paths = paths_response.json()

            expected_prefix = f"{verified_owner_id}/{assessment_id}/"
            for image in image_paths:
                object_path = image.get("storage_path")
                if (
                    image.get("storage_bucket") != BUCKET_NAME
                    or image.get("perspective") not in {"front", "side"}
                    or not isinstance(object_path, str)
                    or not object_path.startswith(expected_prefix)
                ):
                    raise AssessmentOwnershipError(
                        "Assessment image metadata failed owner/path validation."
                    )

                safe_path = quote(object_path, safe="/")
                delete_response = await client.delete(
                    f"{base_url}/storage/v1/object/{BUCKET_NAME}/{safe_path}",
                    headers=headers,
                )
                delete_response.raise_for_status()

    async def cleanup_assessment_images(
        self,
        *,
        verified_owner_id: UUID,
        assessment_id: UUID,
    ) -> None:
        await self.delete_assessment_images(
            verified_owner_id=verified_owner_id,
            assessment_id=assessment_id,
        )
