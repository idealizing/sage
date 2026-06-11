"""Object storage integrations."""

from sage.integrations.storage.base import ObjectStorage
from sage.integrations.storage.cos import cos_storage

__all__ = ["ObjectStorage", "cos_storage"]
