"""Where photo files live. The rest of the app only uses save(), load() and delete().

    key = storage.save(case_id, "diagnosis", data)   # check the photo, write it, return its key
    data = storage.load(key)                          # the same bytes back

A *key* is a short name like ``<case id>/diagnosis/<random>.jpg``. Only the key goes into
``case_images.storage_key``; callers never see folders or file paths.

To add MinIO/S3 later: write a class with the three methods of ``PhotoStorage`` (the key is
the object name), and return it from ``get_storage()`` for ``PHOTO_STORAGE=s3``. No caller
changes.
"""

import hashlib
import io
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from PIL import Image

from app.config import REPO_ROOT, get_settings
from app.ml.classifier import MAX_IMAGE_BYTES  # 5 MB per photo, from openapi.yaml

# The first bytes of a file say what it really is (the file name can lie). JPEG and PNG only.
MAGIC = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}


class UnsupportedPhotoError(ValueError):
    """Not a JPEG or PNG, or a damaged file."""


class PhotoTooLargeError(ValueError):
    """Larger than the contract's limit."""


@dataclass(frozen=True)
class PhotoInfo:
    """What case_images records about a photo."""

    ext: str  # "jpg" or "png"
    sha256: str
    width: int
    height: int


def check(data: bytes) -> str:
    """Size and type only (cheap). Returns "jpg" or "png"."""
    if len(data) > MAX_IMAGE_BYTES:
        raise PhotoTooLargeError(f"the photo is larger than {MAX_IMAGE_BYTES} bytes")
    ext = next((e for magic, e in MAGIC.items() if data.startswith(magic)), None)
    if ext is None:
        raise UnsupportedPhotoError("only JPEG and PNG photos are accepted")
    return ext


def describe(data: bytes) -> PhotoInfo:
    """check(), plus the hash and the size in pixels (read from the header)."""
    ext = check(data)
    try:
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
    except Image.DecompressionBombError as exc:
        raise PhotoTooLargeError("the image has too many pixels") from exc
    except (OSError, SyntaxError) as exc:
        raise UnsupportedPhotoError("the image file cannot be read") from exc
    return PhotoInfo(ext, hashlib.sha256(data).hexdigest(), width, height)


class PhotoStorage(Protocol):
    """The one interface every kind of storage offers."""

    def save(self, case_id: uuid.UUID, kind: str, data: bytes) -> str: ...

    def load(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalStorage:
    """Photos as files under one folder on this computer."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):  # a key like "../../.env" must not get out
            raise ValueError(f"invalid storage key: {key!r}")
        return path

    def save(self, case_id: uuid.UUID, kind: str, data: bytes) -> str:
        ext = check(data)
        # A new name every time, so delete() can never remove a file an older row points to.
        key = f"{case_id}/{kind}/{uuid.uuid4().hex}.{ext}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def load(self, key: str) -> bytes:
        return self._path(key).read_bytes()  # FileNotFoundError if there is no such photo

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def get_storage() -> PhotoStorage:
    """The storage named in the settings (only "local" exists today)."""
    root = get_settings().photo_dir
    return LocalStorage(root if root.is_absolute() else REPO_ROOT / root)


def save(case_id: uuid.UUID, kind: str, data: bytes) -> str:
    return get_storage().save(case_id, kind, data)


def load(key: str) -> bytes:
    return get_storage().load(key)


def delete(key: str) -> None:
    get_storage().delete(key)
