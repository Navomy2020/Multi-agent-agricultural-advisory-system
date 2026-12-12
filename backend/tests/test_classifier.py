"""Disease classifier with the real ONNX model (no database needed)."""

import io
import json

import numpy as np
import onnxruntime as ort
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import REPO_ROOT
from app.main import app
from app.ml.classifier import Classifier, InvalidImageError, get_classifier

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


@pytest.mark.parametrize("kind", ["empty", "not_an_image", "cut_off_jpeg"])
def test_corrupt_image_raises_clear_error(classifier: Classifier, photo: Image.Image, kind: str) -> None:
    jpeg = to_bytes(photo, "JPEG")
    data = {"empty": b"", "not_an_image": b"hello", "cut_off_jpeg": jpeg[: len(jpeg) // 2]}[kind]
    with pytest.raises(InvalidImageError, match="not a readable image"):
        classifier.predict(data)
