"""One explicit offline initialization. Normal starts require both persistent stores."""
import asyncio
import os
import sys
from pathlib import Path

from github_weekly.bootstrap.runtime import prepare_directories, verify_production_paths
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.security.encrypted_store import EncryptedStore
from github_weekly.infrastructure.security.instance import InstanceLock


async def initialize(root: Path, db: Path, credentials: Path, key: Path) -> None:
    if any(root.iterdir()) or any(credentials.iterdir()):
        raise RuntimeError("初始化仅允许全新的空数据及凭证目录")
    prepare_directories(root)
    lock = InstanceLock(root / "runtime/instance.lock")
    lock.acquire()
    try:
        verify_production_paths(root)
        EncryptedStore(credentials, key)
        database, _, reason = await initialize_database(db)
        await database.close()
        if reason:
            raise RuntimeError("新数据库未就绪")
    finally:
        lock.close()


def main() -> None:
    root = Path(os.environ["GHW_DATA_DIR"])
    db = root / "database/github_weekly.sqlite3"
    credentials = Path(os.environ["GHW_CREDENTIALS_DIR"])
    key = Path(os.environ["GHW_MASTER_KEY_FILE"])
    if not key.is_file() or key.stat().st_size != 32:
        raise RuntimeError("主密钥缺失或格式错误")
    if sys.argv[1:] == ["init"]:
        asyncio.run(initialize(root, db, credentials, key))
        return
    for path in (db, credentials / "credentials.enc"):
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f"持久化文件缺失或为空，拒绝启动: {path}")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
