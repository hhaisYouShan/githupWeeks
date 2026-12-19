"""本地密钥隔离：系统 keyring，不将凭据写入 SQLite 或备份。"""

from hashlib import sha256
from pathlib import Path
from uuid import UUID

import keyring
from keyring.errors import PasswordDeleteError


class SecretStore:
    def __init__(self, data_dir: Path) -> None:
        self.service = "github-weekly:" + sha256(str(data_dir.resolve()).encode()).hexdigest()

    def get(self, reference: UUID) -> str | None:
        return keyring.get_password(self.service, str(reference))

    def set(self, reference: UUID, value: str) -> None:
        if not value:
            raise ValueError("密钥不能为空")
        keyring.set_password(self.service, str(reference), value)

    def clear(self, reference: UUID) -> None:
        try:
            keyring.delete_password(self.service, str(reference))
        except PasswordDeleteError:
            if self.get(reference) is not None:
                raise
