"""集中管理部署配置，不保存用户模型密钥。"""

import re
from pathlib import Path
from typing import Literal, Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """本地服务配置；运行数据默认与源码隔离。"""

    model_config = SettingsConfigDict(env_prefix="GHW_", env_file=".env", extra="ignore")

    data_dir: Path = Path.home() / ".github-weekly"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    environment: Literal["development", "production"] = "development"
    secret_backend: Literal["keyring", "encrypted_file"] = "keyring"
    master_key_file: Path | None = None
    credentials_dir: Path | None = None
    trusted_hosts: list[str] = ["localhost", "127.0.0.1", "[::1]"]

    @field_validator("trusted_hosts")
    @classmethod
    def validate_hosts(cls, hosts: list[str]) -> list[str]:
        if not hosts or any(
            h != "[::1]" and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", h) for h in hosts
        ):
            raise ValueError("需要明确的 Host 列表，不允许通配符、协议或端口")
        return [host.lower() for host in hosts]

    @model_validator(mode="after")
    def validate_storage(self) -> Self:
        if self.environment == "production" and (
            "data_dir" not in self.model_fields_set or not self.data_dir.is_absolute()
        ):
            raise ValueError("生产环境必须显式指定绝对路径 GHW_DATA_DIR")
        if self.secret_backend == "encrypted_file":
            key = self.master_key_file
            directory = (self.credentials_dir or self.data_dir / "secrets").resolve()
            if key is None or not key.is_absolute() or key.resolve().is_relative_to(directory):
                raise ValueError("需要独立的 GHW_MASTER_KEY_FILE 绝对路径")
            database = self.data_dir.resolve() / "database"
            if directory.is_relative_to(database) or key.resolve().is_relative_to(database):
                raise ValueError("凭证及主密钥不得位于数据库目录")
        return self
