"""Disease classifier with the real ONNX model (no database needed)."""

import io
import json
import logging

import numpy as np
import onnxruntime as ort
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import REPO_ROOT
from app.main import app
from app.ml.classifier import (
    MAX_IMAGE_BYTES,
    Classifier,
    CorruptImageError,
    ImageTooLargeError,
    ImageTooSmallError,
    InvalidImageError,
    get_classifier,
)

MODEL_DIR = REPO_ROOT / "disease_classifier_v1"
EXIF_ORIENTATION = 274  # number of the EXIF "orientation" tag


@pytest.fixture(scope="module")
def classifier() -> Classifier:
    return get_classifier()


@pytest.fixture(scope="module")
def photo() -> Image.Image:
    """Portrait leaf-like picture that looks different when turned."""
    y, x = np.mgrid[0:640, 0:480]
    rgb = np.stack([x * 255 // 479, 120 + y * 100 // 639, 40 + (x // 40 % 2) * 60], axis=-1)
    rgb[100:180, 60:300] = (120, 70, 30)
    return Image.fromarray(rgb.astype(np.uint8))


def to_bytes(img: Image.Image, fmt: str = "PNG", orientation: int | None = None) -> bytes:
    exif = Image.Exif()
    if orientation:
        exif[EXIF_ORIENTATION] = orientation
    buffer = io.BytesIO()
    img.save(buffer, fmt, exif=exif)
    return buffer.getvalue()


def test_model_is_loaded_once_at_startup(monkeypatch: pytest.MonkeyPatch, photo: Image.Image) -> None:
    loads = []
    real_session = ort.InferenceSession

    def counting_session(*args, **kwargs):
        loads.append(args)
        return real_session(*args, **kwargs)

    monkeypatch.setattr(ort, "InferenceSession", counting_session)
    get_classifier.cache_clear()
    with TestClient(app):  # "with" runs the startup code
        assert len(loads) == 1
        get_classifier().predict(to_bytes(photo))
        get_classifier().predict(to_bytes(photo))
    assert len(loads) == 1


def test_probs_are_softmax_of_logits_over_temperature(classifier: Classifier, photo: Image.Image) -> None:
    p = classifier.predict(to_bytes(photo))
    temperature = json.loads((MODEL_DIR / "temperature.json").read_text())["temperature"]
    e = np.exp(p.logits.astype(np.float64) / temperature)

    assert sum(p.probs.values()) == pytest.approx(1, abs=1e-6)
    assert list(p.probs.values()) == pytest.approx(list(e / e.sum()), abs=1e-6)


def test_class_order_is_class_names_json(classifier: Classifier, photo: Image.Image) -> None:
    names = json.loads((MODEL_DIR / "class_names.json").read_text())
    p = classifier.predict(to_bytes(photo))
    best = np.argsort(-p.logits)[:3]

    assert list(p.probs) == names
    assert p.logits.shape == (len(names),)
    assert p.top3 == [{"disease_id": names[i], "prob": p.probs[names[i]]} for i in best]


@pytest.mark.parametrize(
    ("orientation", "stored_as"),
    [(3, Image.Transpose.ROTATE_180), (6, Image.Transpose.ROTATE_90), (8, Image.Transpose.ROTATE_270)],
)
def test_sideways_photo_with_exif_gives_same_result(
    classifier: Classifier, photo: Image.Image, orientation: int, stored_as: Image.Transpose
) -> None:
    sideways = photo.transpose(stored_as)
    upright = classifier.predict(to_bytes(photo))
    with_exif = classifier.predict(to_bytes(sideways, orientation=orientation))
    without_exif = classifier.predict(to_bytes(sideways))

    assert with_exif.top3[0]["disease_id"] == upright.top3[0]["disease_id"]
    np.testing.assert_allclose(with_exif.logits, upright.logits, atol=1e-5)
    # The test only means something if turning the picture does change the output.
    assert not np.allclose(without_exif.logits, upright.logits, atol=1e-2)


def test_energy_is_returned_and_logged(
    classifier: Classifier, photo: Image.Image, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.ml.classifier"):
        p = classifier.predict(to_bytes(photo))
    t = classifier.temperature

    assert p.energy == pytest.approx(-t * np.log(np.exp(p.logits.astype(np.float64) / t).sum()))
    assert f"energy={p.energy:.3f}" in caplog.text


@pytest.mark.parametrize("data", [b"", b"hello, I am a text file"])
def test_non_image_file(classifier: Classifier, data: bytes) -> None:
    with pytest.raises(InvalidImageError, match="not a readable image") as error:
        classifier.predict(data)
    assert error.type is InvalidImageError  # not one of the more specific errors


def test_corrupt_jpeg(classifier: Classifier, photo: Image.Image) -> None:
    jpeg = to_bytes(photo, "JPEG")
    with pytest.raises(CorruptImageError, match="damaged or incomplete"):
        classifier.predict(jpeg[: len(jpeg) // 2])


def test_tiny_image(classifier: Classifier, photo: Image.Image) -> None:
    classifier.predict(to_bytes(photo.resize((384, 384))))  # the smallest allowed size
    with pytest.raises(ImageTooSmallError, match="383 x 640"):
        classifier.predict(to_bytes(photo.resize((383, 640))))


def test_too_many_bytes(classifier: Classifier, photo: Image.Image) -> None:
    png = to_bytes(photo)
    # Bytes after the end of a PNG are ignored, so only the file size makes the difference.
    classifier.predict(png.ljust(MAX_IMAGE_BYTES, b"\0"))
    with pytest.raises(ImageTooLargeError, match="larger than 5 MB"):
        classifier.predict(png.ljust(MAX_IMAGE_BYTES + 1, b"\0"))


# 100 million pixels is over our limit; from 179 million Pillow itself refuses to open the file.
@pytest.mark.parametrize("side", [10_000, 14_000])
@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
def test_too_many_pixels_in_a_small_file(classifier: Classifier, side: int) -> None:
    data = to_bytes(Image.new("1", (side, side)))
    assert len(data) < MAX_IMAGE_BYTES
    with pytest.raises(ImageTooLargeError, match="too many pixels"):
        classifier.predict(data)
