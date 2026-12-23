"""app/storage.py: save and load photos. No database needed."""

import hashlib
import uuid

import pytest
from photos import good_photo

from app import storage
from app.config import REPO_ROOT, get_settings

CASE_ID = uuid.uuid4()
PNG_HEADER = b"\x89PNG\r\n\x1a\n"
LIMIT = 5 * 1024 * 1024  # openapi.yaml: "max 5 MB each"


@pytest.fixture(autouse=True)
def photo_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTO_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_save_then_load_gives_the_same_bytes(photo_folder) -> None:
    key = storage.save(CASE_ID, "diagnosis", good_photo())

    assert storage.load(key) == good_photo()
    assert key.startswith(f"{CASE_ID}/diagnosis/") and key.endswith(".jpg")
    assert (photo_folder / key).is_file()


def test_every_save_gets_its_own_key_and_delete_removes_only_that_one() -> None:
    first = storage.save(CASE_ID, "retake", good_photo())
    second = storage.save(CASE_ID, "retake", good_photo())
    assert first != second

    storage.delete(second)

    assert storage.load(first) == good_photo()
    with pytest.raises(FileNotFoundError):
        storage.load(second)


def test_describe_gives_hash_and_size() -> None:
    info = storage.describe(good_photo())
    assert info.ext == "jpg" and info.sha256 == hashlib.sha256(good_photo()).hexdigest()
    assert info.width > 0 and info.height > 0


@pytest.mark.parametrize("data", [b"", b"GIF89a....", b"%PDF-1.7", b"plain text"])
def test_other_file_types_are_rejected(data, photo_folder) -> None:
    with pytest.raises(storage.UnsupportedPhotoError):
        storage.save(CASE_ID, "diagnosis", data)
    assert not list(photo_folder.rglob("*"))


def test_a_damaged_png_is_rejected_by_describe() -> None:
    with pytest.raises(storage.UnsupportedPhotoError):
        storage.describe(PNG_HEADER + b"not really a png")


def test_the_size_limit(photo_folder) -> None:
    at_limit = PNG_HEADER + b"0" * (LIMIT - len(PNG_HEADER))
    storage.save(CASE_ID, "diagnosis", at_limit)
    with pytest.raises(storage.PhotoTooLargeError):
        storage.save(CASE_ID, "diagnosis", at_limit + b"0")


@pytest.mark.parametrize("key", ["../outside.jpg", "a/../../outside.jpg", str(REPO_ROOT / ".env")])
def test_a_key_cannot_leave_the_photo_folder(key) -> None:
    with pytest.raises(ValueError):
        storage.load(key)
