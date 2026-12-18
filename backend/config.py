import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
ROBOT = yaml.safe_load((ROOT / "config/robot.yaml").read_text())
GESTURES = json.loads((ROOT / "config/gestures.json").read_text())
Language = Literal["zh-CN", "ja-JP", "en-US"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_text_model: str = "deepseek-flash"
    deepseek_vision_model: str = "deepseek-flash"
    deepseek_timeout_sec: float = Field(10, gt=0, le=120)
    host: str = "0.0.0.0"
    port: int = Field(8000, gt=0, le=65535)
    default_language: Language = "zh-CN"
    access_passphrase: SecretStr = SecretStr("")
    max_sessions: int = Field(10, ge=0)
    rate_limit_per_min: int = Field(0, ge=0)
    log_dir: Path = ROOT / "logs"
