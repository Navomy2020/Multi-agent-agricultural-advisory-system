"""Rice disease classifier: runs disease_classifier_v1/model.onnx on the CPU.

preprocess() is a copy of training/eval_onnx.py, the script that reproduced the
reported test metrics. Do not "improve" it: the model only performs as measured
if it sees pixels prepared in exactly this way.
"""

import io
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import REPO_ROOT, get_settings

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB per photo, from docs/contracts/openapi.yaml
# A small file can unpack into a picture that fills the memory, so pixels are limited too.
# This is Pillow's own safety limit, about 89 million pixels.
MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS


class InvalidImageError(ValueError):
    """The photo cannot be used (API: 422). Raised as is when the file is not an image."""


class CorruptImageError(InvalidImageError):
    """It is an image file, but damaged or cut off (API: 422)."""


class ImageTooSmallError(InvalidImageError):
    """Fewer pixels than the model needs (API: 422)."""


class ImageTooLargeError(ValueError):
    """Too many bytes or too many pixels (API: 413)."""


@dataclass(frozen=True)
class Prediction:
    top3: list[dict[str, str | float]]  # [{"disease_id": ..., "prob": ...}], best first
    probs: dict[str, float]  # all classes, in class_names.json order (the engine needs all)
    logits: np.ndarray  # raw model output, before temperature; internal
    energy: float  # out-of-distribution score; lower (more negative) = more like the training photos


def decode_image(image_bytes: bytes, min_side: int) -> Image.Image:
    """Bytes -> upright image. Phones often store a photo sideways plus an EXIF "rotate me" tag."""
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ImageTooLargeError(f"The file is larger than {MAX_IMAGE_BYTES // 1024**2} MB.")
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:  # reads only the header
            check_size(*img.size, min_side)
            img.load()  # decodes the pixels
            return ImageOps.exif_transpose(img)
    except (ImageTooSmallError, ImageTooLargeError):
        raise
    except Image.DecompressionBombError as exc:
        raise ImageTooLargeError("The image has too many pixels.") from exc
    except UnidentifiedImageError as exc:
        raise InvalidImageError("The file is not a readable image.") from exc
    except (OSError, SyntaxError, ValueError) as exc:
        raise CorruptImageError("The image file is damaged or incomplete.") from exc


def check_size(width: int, height: int, min_side: int) -> None:
    if width * height > MAX_IMAGE_PIXELS:
        raise ImageTooLargeError(f"The image has too many pixels ({width} x {height}).")
    if min(width, height) < min_side:
        raise ImageTooSmallError(
            f"The image is too small ({width} x {height}); each side needs at least {min_side} pixels."
        )


def preprocess(img: Image.Image, pre: dict) -> np.ndarray:
    """preprocess.json -> float32 [3,H,W]. Copied from training/eval_onnx.py."""
    img = img.convert("RGB")
    s = pre["resize_shorter_side_to"]
    w, h = img.size
    r = s / min(w, h)
    img = img.resize((round(w * r), round(h * r)), Image.BILINEAR)
    w, h = img.size
    c = pre["center_crop"]
    left, top = (w - c) // 2, (h - c) // 2
    x = np.asarray(img.crop((left, top, left + c, top + c)), dtype=np.float32) / 255.0
    x = (x - np.array(pre["mean"], dtype=np.float32)) / np.array(pre["std"], dtype=np.float32)
    return x.transpose(2, 0, 1).astype(np.float32)


def softmax(logits: np.ndarray) -> np.ndarray:
    """float64, so the probabilities sum to 1 within the engine's 1e-6 tolerance."""
    z = logits.astype(np.float64)
    e = np.exp(z - z.max())
    return e / e.sum()


def energy_score(logits: np.ndarray, temperature: float) -> float:
    """-T * logsumexp(logits / T). No threshold yet: we only collect values."""
    z = logits.astype(np.float64) / temperature
    return float(-temperature * np.logaddexp.reduce(z))  # logaddexp.reduce is logsumexp


class Classifier:
    def __init__(self, model_path: Path) -> None:
        def read(name: str):
            return json.loads((model_path.parent / name).read_text(encoding="utf-8"))

        self.class_names: list[str] = read("class_names.json")
        self.temperature: float = read("temperature.json")["temperature"]
        self._pre: dict = read("preprocess.json")
        self._session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])

    def predict(self, image_bytes: bytes) -> Prediction:
        """Raises InvalidImageError (or a subclass) or ImageTooLargeError for an unusable photo."""
        # Below the model's input size a photo would have to be blown up, so it is refused.
        img = decode_image(image_bytes, min_side=self._pre["resize_shorter_side_to"])
        x = preprocess(img, self._pre)
        logits = self._session.run([self._pre["output_name"]], {self._pre["input_name"]: x[None]})[0][0]
        probs = softmax(logits / self.temperature)
        best = np.argsort(-probs)[:3]
        energy = energy_score(logits, self.temperature)
        logger.info("ood energy=%.3f top1=%s prob=%.3f", energy, self.class_names[best[0]], probs[best[0]])
        return Prediction(
            top3=[{"disease_id": self.class_names[i], "prob": float(probs[i])} for i in best],
            probs=dict(zip(self.class_names, probs.tolist(), strict=True)),
            logits=logits,
            energy=energy,
        )


@lru_cache
def get_classifier() -> Classifier:
    """The one classifier of this process. main.py calls this at startup."""
    return Classifier(REPO_ROOT / get_settings().onnx_model_path)
