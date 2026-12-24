"""Single encrypted vault. Every read-modify-write holds the same stable lock inode."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class VaultError(RuntimeError):
    pass


class EncryptedStore:
    def __init__(self, directory: Path, key_file: Path):
        self.directory = directory
        self.path = directory / "credentials.enc"
        try:
            key = key_file.read_bytes()
        except OSError:
            raise VaultError("主密钥文件缺失或无法读取") from None
        if len(key) != 32:
            raise VaultError("主密钥必须为 32 字节原始随机数据")
        self.cipher = AESGCM(key)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._lock():
            if not os.path.lexists(self.path):
                self._write({})
            self._read()

    def _lock(self):
        import fcntl

        handle = (self.directory / ".vault.lock").open("a+b")
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        except BaseException:
            handle.close()
            raise
        return handle

    def _read(self) -> dict[str, str]:
        try:
            data = self.path.read_bytes()
            raw = self.cipher.decrypt(data[:12], data[12:], b"ghw-v1")
            values = json.loads(raw)
            if not isinstance(values, dict) or not all(
                isinstance(v, str) and v for v in values.values()
            ):
                raise ValueError
            return values
        except (InvalidTag, ValueError, OSError):
            raise VaultError("主密钥不匹配或凭证文件损坏、不可读") from None

    def _write(self, values: dict[str, str]) -> None:
        nonce = os.urandom(12)
        data = self.cipher.encrypt(nonce, json.dumps(values).encode(), b"ghw-v1")
        with NamedTemporaryFile(dir=self.directory, delete=False) as handle:
            temp = Path(handle.name)
            try:
                handle.write(nonce + data)
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                os.replace(temp, self.path)
            finally:
                temp.unlink(missing_ok=True)

    def get(self, reference: UUID) -> str | None:
        with self._lock():
            return self._read().get(str(reference))

    def update(self, reference: UUID, value: str | None) -> None:
        with self._lock():
            values = self._read()
            if value is None:
                values.pop(str(reference), None)
            else:
                values[str(reference)] = value
            self._write(values)
