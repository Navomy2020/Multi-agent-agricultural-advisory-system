"""Make synthetic "bad photos" for tuning the input gate (we have no real ones yet).

Takes 300 random test-set photos (fixed seed, so the same photos every run) and saves
degraded copies to data/gate_synthetic/ (git-ignored):

    motion       motion blur (shaky hand)               kernel length 5 / 9 / 15 / 25 px
    gaussian     Gaussian blur (out of focus)           sigma 1 / 2 / 3.5 / 6 px
    dark         gamma + sensor noise                   gamma 1.5 / 2 / 2.8 / 4, noise sd 3 / 5 / 8 / 12
    overexposed  brightness up (clipped), contrast down  +40 / +70 / +100 / +130, contrast x0.9 / 0.8 / 0.7 / 0.6

Severity s1 (mild) to s4 (severe). File name: <image_id>__<type>_s<severity>.jpg,
for example 100382__motion_s3.jpg. manifest.csv lists every file with its true label;
the originals are listed too (type "original", severity 0), pointing at the dataset file.

These photos are ONLY for choosing gate thresholds; never report CNN accuracy on them.

Run from the repository root:

    .venv/Scripts/python scripts/make_degraded.py
"""

import csv
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "training/data/paddy"
OUT_DIR = ROOT / "data/gate_synthetic"
N_IMAGES = 300
SEED = 0
JPEG_QUALITY = 95  # phones save JPEG too; 95 keeps compression artefacts small

# One parameter tuple per severity s1..s4.
MOTION_LENGTH = [5, 9, 15, 25]
GAUSSIAN_SIGMA = [1.0, 2.0, 3.5, 6.0]
DARK_GAMMA_NOISE = [(1.5, 3), (2.0, 5), (2.8, 8), (4.0, 12)]
OVEREXPOSED_OFFSET_CONTRAST = [(40, 0.9), (70, 0.8), (100, 0.7), (130, 0.6)]


def motion_blur(rgb: np.ndarray, length: int, angle: float) -> np.ndarray:
    """Average along a straight line of `length` pixels at `angle` degrees."""
    kernel = np.zeros((length, length), np.float32)
    c, r = (length - 1) / 2, (length - 1) / 2
    dx, dy = r * np.cos(np.radians(angle)), r * np.sin(np.radians(angle))
    cv2.line(kernel, (round(c - dx), round(c - dy)), (round(c + dx), round(c + dy)), 1.0, 1)
    return cv2.filter2D(rgb, -1, kernel / kernel.sum(), borderType=cv2.BORDER_REFLECT)


def gaussian_blur(rgb: np.ndarray, sigma: float) -> np.ndarray:
    return cv2.GaussianBlur(rgb, (0, 0), sigma)


def dark(rgb: np.ndarray, gamma: float, noise_sd: float, rng: np.random.Generator) -> np.ndarray:
    """gamma > 1 darkens; the noise imitates a phone sensor in low light."""
    x = 255.0 * (rgb / 255.0) ** gamma + rng.normal(0, noise_sd, rgb.shape)
    return np.clip(x, 0, 255).round().astype(np.uint8)


def overexposed(rgb: np.ndarray, offset: float, contrast: float) -> np.ndarray:
    """Lower contrast around mid-grey, then brighten; values above 255 are clipped (lost)."""
    x = (rgb.astype(np.float64) - 128) * contrast + 128 + offset
    return np.clip(x, 0, 255).round().astype(np.uint8)


def main() -> None:
    with open(ROOT / "training/splits.csv", newline="", encoding="utf-8") as f:
        test = [row for row in csv.DictReader(f) if row["split"] == "test"]
    rng_pick = random.Random(SEED)
    chosen = sorted(rng_pick.sample(test, N_IMAGES), key=lambda row: row["image_id"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    rows = []
    for i, row in enumerate(chosen):
        src = DATA_DIR / row["path"]
        stem = Path(row["image_id"]).stem
        rgb = np.asarray(Image.open(src).convert("RGB"))
        rng = np.random.default_rng(SEED + i)  # own seed per photo: same noise every run
        angle = float(rng.uniform(0, 180))  # shake direction differs per photo
        rows.append([src.relative_to(ROOT).as_posix(), row["image_id"], row["label"], "original", 0, ""])
        copies = []
        for s in range(4):
            copies.append(("motion", s, motion_blur(rgb, MOTION_LENGTH[s], angle), f"len={MOTION_LENGTH[s]}"))
            copies.append(("gaussian", s, gaussian_blur(rgb, GAUSSIAN_SIGMA[s]), f"sigma={GAUSSIAN_SIGMA[s]}"))
            g, n = DARK_GAMMA_NOISE[s]
            copies.append(("dark", s, dark(rgb, g, n, rng), f"gamma={g},noise={n}"))
            o, c = OVEREXPOSED_OFFSET_CONTRAST[s]
            copies.append(("overexposed", s, overexposed(rgb, o, c), f"offset={o},contrast={c}"))
        for kind, s, out, param in copies:
            path = OUT_DIR / f"{stem}__{kind}_s{s + 1}.jpg"
            Image.fromarray(out).save(path, quality=JPEG_QUALITY)
            rows.append([path.relative_to(ROOT).as_posix(), row["image_id"], row["label"], kind, s + 1, param])
        if (i + 1) % 50 == 0:
            print(f"{i + 1} / {N_IMAGES} photos")

    with open(OUT_DIR / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "image_id", "label", "type", "severity", "param"])
        writer.writerows(rows)
    print(f"Wrote {len(rows) - N_IMAGES} degraded copies of {N_IMAGES} photos to {OUT_DIR}")


if __name__ == "__main__":
    main()
