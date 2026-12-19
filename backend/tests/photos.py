"""Photos for the tests: a real test-set photo if training/data/paddy is here, else a synthetic leaf."""

import csv
import io

import cv2
import numpy as np
from PIL import Image

from app.config import REPO_ROOT

PADDY = REPO_ROOT / "training/data/paddy"


def synthetic_leaf(width: int = 480, height: int = 640) -> np.ndarray:
    """Sharp, evenly lit, green, with fine texture (passes the input gate)."""
    rng = np.random.default_rng(0)
    y, x = np.mgrid[0:height, 0:width]
    green = 125 + ((x + y // 3) // 12 % 2) * 40 + rng.normal(0, 18, (height, width))
    return np.clip(np.stack([green * 0.6, green, green * 0.45], axis=-1), 0, 255).astype(np.uint8)


def real_photo(index: int = 0) -> np.ndarray | None:
    with open(REPO_ROOT / "training/splits.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["split"] == "test"]
    path = PADDY / rows[index]["path"]
    return np.asarray(Image.open(path).convert("RGB")) if path.exists() else None


def jpeg(rgb: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(rgb).save(buffer, "JPEG", quality=92)
    return buffer.getvalue()


def good_photo(index: int = 0) -> bytes:
    rgb = real_photo(index)
    return jpeg(rgb if rgb is not None else synthetic_leaf())


def blurry_photo() -> bytes:
    rgb = real_photo(0)
    return jpeg(cv2.GaussianBlur(rgb if rgb is not None else synthetic_leaf(), (0, 0), 6))
