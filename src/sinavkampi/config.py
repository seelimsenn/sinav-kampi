"""Settings, read from environment variables so nothing machine-specific is committed."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    chat_model: str
    embed_model: str
    ollama_url: str
    port: int


def load_settings(env: dict[str, str] | None = None) -> Settings:
    env = dict(os.environ) if env is None else env
    url = env.get("SINAV_KAMPI_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    if urlsplit(url).hostname not in LOOPBACK_HOSTS:
        # Document text is sent to this address, so it must be this computer.
        raise ValueError(f"SINAV_KAMPI_OLLAMA_URL must point to this computer, got {url!r}")
    return Settings(
        data_dir=Path(env.get("SINAV_KAMPI_DATA", "data")),
        chat_model=env.get("SINAV_KAMPI_MODEL", "qwen3.5:4b"),
        embed_model=env.get("SINAV_KAMPI_EMBED_MODEL", "qwen3-embedding:0.6b"),
        ollama_url=url,
        port=int(env.get("SINAV_KAMPI_PORT", "8765")),
    )
