"""Application settings, read from environment variables and the root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field as PydanticField
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # extra="ignore": .env also holds POSTGRES_* values, which only Docker reads.
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str
    app_env: str = "dev"
    onnx_model_path: Path = Path("disease_classifier_v1/model.onnx")
    # Uploaded photos (app/storage.py). "local" = a folder on this computer; MinIO/S3 later.
    # Only the key (a path below the folder) goes into case_images.storage_key.
    photo_storage: Literal["local"] = "local"
    photo_dir: Path = Path("data/images")
    # Who writes treatment plans (app/plans/provider.py): "stub" = the contract's sample plan,
    # "generator" = member B's treatment generator.
    plan_provider: Literal["stub", "generator"] = "stub"
    # DEMO ONLY. If the generator fails, answer with the sample (blast) plan instead of a 500.
    plan_stub_fallback: bool = False
    # Check-in days after the plan (DECISIONS.md #1). IMPROVING on the LAST one closes the case.
    # [7] = Day 7 only.
    followup_days: list[Literal[7, 14]] = PydanticField([7, 14], min_length=1)
    # Days from a check-in to the next check date, when the case stays open.
    followup_interval_days: int = PydanticField(7, ge=1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
