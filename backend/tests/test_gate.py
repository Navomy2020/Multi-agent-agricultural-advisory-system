"""Input gate (app/ml/gate.py) with the real thresholds of gate_config.yaml."""

import csv
import io

import cv2
import numpy as np
import pytest
import yaml
from PIL import Image

from app.config import REPO_ROOT
from app.ml import gate
from app.ml.classifier import Classifier, get_classifier

MESSAGE_KEYS = yaml.safe_load((REPO_ROOT / "docs/contracts/message_keys.yaml").read_text(encoding="utf-8"))
TEST_PHOTOS = REPO_ROOT / "training/data/paddy"  # not in git; tests using it are skipped without it


def leaf_like(width: int = 480, height: int = 640) -> np.ndarray:
    """A sharp, evenly lit, green picture with fine texture and edges (like the test photos)."""
    rng = np.random.default_rng(0)
    y, x = np.mgrid[0:height, 0:width]
    stripes = ((x + y // 3) // 12 % 2) * 40  # leaf-vein-like sharp edges
    texture = rng.normal(0, 18, (height, width))
    green = 125 + stripes + texture
    rgb = np.stack([green * 0.6, green, green * 0.45], axis=-1)
    return np.clip(rgb, 0, 255).astype(np.uint8)


def blurred(rgb: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(rgb, (0, 0), 6)


def darkened(rgb: np.ndarray) -> np.ndarray:
    return (rgb * 0.2).astype(np.uint8)


def brightened(rgb: np.ndarray) -> np.ndarray:
    return np.clip(rgb.astype(np.int16) + 150, 0, 255).astype(np.uint8)


def first_test_photo() -> np.ndarray:
    with open(REPO_ROOT / "training/splits.csv", newline="", encoding="utf-8") as f:
        row = next(r for r in csv.DictReader(f) if r["split"] == "test")
    path = TEST_PHOTOS / row["path"]
    if not path.exists():
        pytest.skip(f"test photo not available: {path}")
    return np.asarray(Image.open(path).convert("RGB"))


@pytest.fixture(params=["synthetic", "test_set"])
def sharp(request: pytest.FixtureRequest) -> np.ndarray:
    return leaf_like() if request.param == "synthetic" else first_test_photo()


def check(rgb: np.ndarray) -> gate.GateResult:
    return gate.check(Image.fromarray(rgb))


def test_sharp_photo_passes(sharp: np.ndarray) -> None:
    result = check(sharp)
    assert result.passed, result.measurements
    assert result.reason is None


@pytest.mark.parametrize(
    ("degrade", "reason"),
    [(blurred, "gate.blurry"), (darkened, "gate.dark"), (brightened, "gate.overexposed")],
)
def test_degraded_copy_gets_its_reason(sharp: np.ndarray, degrade, reason: str) -> None:
    result = check(degrade(sharp))
    assert result.reason == reason, result.measurements


def test_reasons_are_exactly_the_message_keys() -> None:
    assert (gate.BLURRY, gate.DARK, gate.OVEREXPOSED) == ("gate.blurry", "gate.dark", "gate.overexposed")
    for reason in gate.REASONS:
        assert reason in MESSAGE_KEYS, f"{reason} is not in docs/contracts/message_keys.yaml"


def test_measured_at_a_fixed_size() -> None:
    size = gate.load_config()["measure"]["size"]
    for w, h in [(480, 640), (3000, 4000), (640, 384)]:
        assert gate.to_gray_square(Image.new("RGB", (w, h)), size).shape == (size, size)


def test_photo_size_hardly_changes_the_blur_value() -> None:
    """The same picture at the test photos' 480 x 640 and blown up to 12 MP measures alike.

    Without the fixed size, the raw Laplacian variance of the 12 MP copy is hundreds of
    times lower (real test photos, 2026-12-17: 1312 -> 3.6); with it, about 5-15% higher.
    """
    small = leaf_like()
    big = cv2.resize(small, (3000, 4000), interpolation=cv2.INTER_CUBIC)
    a, b = check(big).measurements.blur, check(small).measurements.blur
    assert a == pytest.approx(b, rel=0.25)


def test_thresholds_come_from_the_config_file() -> None:
    t = gate.load_config()["thresholds"]
    assert set(t) == {"blur_min", "mean_min", "dark_share_max", "mean_max", "bright_share_max"}


def png(rgb: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(rgb).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture(scope="module")
def classifier() -> Classifier:
    return get_classifier()


def test_classify_runs_the_gate_before_the_model(
    classifier: Classifier, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    monkeypatch.setattr(classifier, "_predict_image", lambda img: calls.append(img) or "prediction")

    refused = classifier.classify(png(blurred(leaf_like())))
    assert refused.gate.reason == "gate.blurry"
    assert refused.prediction is None
    assert calls == []  # the model never ran

    passed = classifier.classify(png(leaf_like()))
    assert passed.gate.passed
    assert passed.prediction == "prediction"
    assert len(calls) == 1
