"""本地密钥隔离：系统 keyring 或加密文件，不将凭据写入 SQLite 或备份。"""

from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from .encrypted_store import EncryptedStore
import keyring
from keyring.errors import PasswordDeleteError


class SecretStore:
    def __init__(self, data_dir: Path, *, vault: "EncryptedStore | None" = None) -> None:
        self.vault = vault
        self.service = "github-weekly:" + sha256(str(data_dir.resolve()).encode()).hexdigest()

    def get(self, reference: UUID) -> str | None:
        if self.vault:
            return self.vault.get(reference)
        return keyring.get_password(self.service, str(reference))

    def set(self, reference: UUID, value: str) -> None:
        if not value:
            raise ValueError("密钥不能为空")
        if self.vault:
            return self.vault.update(reference, value)
        keyring.set_password(self.service, str(reference), value)

    def clear(self, reference: UUID) -> None:
        if self.vault:
            return self.vault.update(reference, None)
        try:
            keyring.delete_password(self.service, str(reference))
        except PasswordDeleteError:
            if self.get(reference) is not None:
                raise
