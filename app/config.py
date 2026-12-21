import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_dir: Path
    jwt_secret: str
    username: str
    password: str
    token_minutes: int
    dataset_version: str


def get_settings() -> Settings:
    secret = os.environ.get("JWT_SECRET", "")
    username = os.environ.get("APP_USERNAME", "")
    password = os.environ.get("APP_PASSWORD", "")
    if len(secret.encode()) < 32 or not username or not password:
        raise RuntimeError("Set JWT_SECRET (32+ bytes), APP_USERNAME and APP_PASSWORD")
    minutes = int(os.environ.get("TOKEN_MINUTES", "60"))
    if minutes <= 0:
        raise RuntimeError("TOKEN_MINUTES must be positive")
    dataset_version = os.getenv("DATASET_VERSION", "local-dataset").strip()
    if not 1 <= len(dataset_version) <= 200:
        raise RuntimeError("DATASET_VERSION must contain 1–200 characters")
    return Settings(os.environ["DATABASE_URL"], Path(os.getenv("DATA_DIR", "data")),
                    secret, username, password, minutes,
                    dataset_version)
