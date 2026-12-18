"""集中管理部署配置，不保存用户模型密钥。"""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """本地服务配置；运行数据默认与源码隔离。"""

    model_config = SettingsConfigDict(env_prefix="GHW_", env_file=".env", extra="ignore")

    data_dir: Path = Path.home() / ".github-weekly"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
