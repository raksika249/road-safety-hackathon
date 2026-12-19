from uuid import UUID

import pytest

from app.services.storage import StorageAdapter
from app.settings import Settings


def test_storage_path_is_generated_from_verified_owner_and_perspective() -> None:
    adapter = StorageAdapter(Settings(_env_file=None))

    path = adapter._object_path(
        UUID("a59bb58a-1742-4ac7-a7b1-38a3ba4a1171"),
        UUID("14aed6bc-00ba-424f-9792-27483f79792c"),
        "side",
        "image/jpeg",
    )

    assert path == (
        "a59bb58a-1742-4ac7-a7b1-38a3ba4a1171/14aed6bc-00ba-424f-9792-27483f79792c/side.jpg"
    )


def test_storage_path_rejects_unexpected_perspectives_and_media_types() -> None:
    with pytest.raises(ValueError):
        StorageAdapter._object_path(
            UUID("a59bb58a-1742-4ac7-a7b1-38a3ba4a1171"),
            UUID("14aed6bc-00ba-424f-9792-27483f79792c"),
            "../other",
            "image/jpeg",
        )
