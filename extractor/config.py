from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_VALID_QUALITIES = {0, 128, 192, 256, 320}
_VALID_FORMATS = {"mp3", "m4a", "ogg", "wav"}


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    output_dir: Path = Path("downloads")
    default_quality: int = 192
    default_format: str = "mp3"
    api_port: int = 8765

    @field_validator("default_quality")
    @classmethod
    def validate_quality(cls, v: int) -> int:
        if v not in _VALID_QUALITIES:
            raise ValueError(f"quality must be one of {sorted(_VALID_QUALITIES)}")
        return v

    @field_validator("default_format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        v = v.lower()
        if v not in _VALID_FORMATS:
            raise ValueError(f"format must be one of {sorted(_VALID_FORMATS)}")
        return v


def get_config() -> Config:
    return Config()
