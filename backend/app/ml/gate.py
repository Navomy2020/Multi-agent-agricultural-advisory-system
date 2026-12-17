"""Input gate: refuses blurry, dark or overexposed photos before the CNN runs.

check(image) returns a GateResult. result.reason is None when the photo may go to the
model (PASS); otherwise it is the message key of D's catalogue
(docs/contracts/message_keys.yaml) that tells the farmer why to take the photo again.

All numbers (the measuring size and every threshold) live in gate_config.yaml, not here.
They were chosen with scripts/tune_gate.py; see README.md in this folder.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import yaml
from PIL import Image

CONFIG_PATH = Path(__file__).with_name("gate_config.yaml")

# Retake reasons: exactly the keys in docs/contracts/message_keys.yaml.
BLURRY = "gate.blurry"
DARK = "gate.dark"
OVEREXPOSED = "gate.overexposed"  # the catalogue has no "gate.bright"; this is its key for too bright
REASONS = (DARK, OVEREXPOSED, BLURRY)


@dataclass(frozen=True)
class Measurements:
    blur: float  # variance of the Laplacian; low = few sharp edges = blurry
    mean: float  # mean brightness, 0 (black) to 255 (white)
    dark_share: float  # share of pixels at or below measure.near_black, 0 to 1
    bright_share: float  # share of pixels at or above measure.near_white, 0 to 1


@dataclass(frozen=True)
class GateResult:
    reason: str | None  # None = PASS; else one of REASONS
    measurements: Measurements

    @property
    def passed(self) -> bool:
        return self.reason is None


@lru_cache
def load_config(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def to_gray_square(image: Image.Image, size: int) -> np.ndarray:
    """The square the CNN looks at (shorter side to `size`, centre crop), in grey, uint8.

    Always the same size, so the size of the original photo does not change the numbers.
    INTER_AREA averages pixels when shrinking; plain bilinear would skip pixels and
    leave jagged edges that look "sharp" to the Laplacian.
    """
    gray = np.asarray(image.convert("L"))
    h, w = gray.shape
    r = size / min(w, h)
    new_w, new_h = max(size, round(w * r)), max(size, round(h * r))
    shrinking = r < 1
    gray = cv2.resize(gray, (new_w, new_h), interpolation=cv2.INTER_AREA if shrinking else cv2.INTER_LINEAR)
    left, top = (new_w - size) // 2, (new_h - size) // 2
    return gray[top : top + size, left : left + size]


def measure(image: Image.Image, config: dict | None = None) -> Measurements:
    m = (config or load_config())["measure"]
    gray = to_gray_square(image, m["size"])
    return Measurements(
        blur=float(cv2.Laplacian(gray, cv2.CV_64F).var()),
        mean=float(gray.mean()),
        dark_share=float((gray <= m["near_black"]).mean()),
        bright_share=float((gray >= m["near_white"]).mean()),
    )


def check(image: Image.Image, config: dict | None = None) -> GateResult:
    """PASS (reason None) or the first retake reason.

    Light is checked before blur: a dark or washed-out photo has few visible edges too,
    and "move to better light" is the advice that helps the farmer in that case.
    """
    config = config or load_config()
    t = config.get("thresholds")
    if not t:
        raise RuntimeError(f"No thresholds in {CONFIG_PATH.name}; run scripts/tune_gate.py first.")
    x = measure(image, config)
    if x.mean < t["mean_min"] or x.dark_share > t["dark_share_max"]:
        reason = DARK
    elif x.mean > t["mean_max"] or x.bright_share > t["bright_share_max"]:
        reason = OVEREXPOSED
    elif x.blur < t["blur_min"]:
        reason = BLURRY
    else:
        reason = None
    return GateResult(reason, x)
