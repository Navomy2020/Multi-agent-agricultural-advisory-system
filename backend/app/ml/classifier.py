"""Rice disease classifier: runs disease_classifier_v1/model.onnx on the CPU.

preprocess() is a copy of training/eval_onnx.py, the script that reproduced the
reported test metrics. Do not "improve" it: the model only performs as measured
if it sees pixels prepared in exactly this way.
"""

import io
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from app.config import REPO_ROOT, get_settings


class InvalidImageError(ValueError):
    """The uploaded bytes are not a readable image."""


@dataclass(frozen=True)
class Prediction:
    top3: list[dict[str, str | float]]  # [{"disease_id": ..., "prob": ...}], best first
    probs: dict[str, float]  # all classes, in class_names.json order (the engine needs all)
    logits: np.ndarray  # raw model output, before temperature; internal, for the OOD energy score


def decode_image(image_bytes: bytes) -> Image.Image:
    """Bytes -> upright image. Phones often store a photo sideways plus an EXIF "rotate me" tag."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.load()  # Image.open only reads the header; this decodes the pixels
            return ImageOps.exif_transpose(img)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidImageError("The file is not a readable image.") from exc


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


class Classifier:
    def __init__(self, model_path: Path) -> None:
        def read(name: str):
            return json.loads((model_path.parent / name).read_text(encoding="utf-8"))

        self.class_names: list[str] = read("class_names.json")
        self.temperature: float = read("temperature.json")["temperature"]
        self._pre: dict = read("preprocess.json")
        self._session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])

    def predict(self, image_bytes: bytes) -> Prediction:
        """Raises InvalidImageError if the bytes are not a readable image."""
        x = preprocess(decode_image(image_bytes), self._pre)
        logits = self._session.run([self._pre["output_name"]], {self._pre["input_name"]: x[None]})[0][0]
        probs = softmax(logits / self.temperature)
        best = np.argsort(-probs)[:3]
        return Prediction(
            top3=[{"disease_id": self.class_names[i], "prob": float(probs[i])} for i in best],
            probs=dict(zip(self.class_names, probs.tolist(), strict=True)),
            logits=logits,
        )


@lru_cache
def get_classifier() -> Classifier:
    """The one classifier of this process. main.py calls this at startup."""
    return Classifier(REPO_ROOT / get_settings().onnx_model_path)
