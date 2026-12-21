"""恢复文件事务：安装、验证、提交及失败回滚。

调用者必须持有恢复锁，排空所有数据库使用者，
并关闭指向当前数据库的全部连接。
"""

import json
from pathlib import Path

from .restore_storage import RestoreStorage


class RestoreTransaction:
    """复用持久化恢复日志管理文件替换事务。"""

    def __init__(self, storage: RestoreStorage) -> None:
        self.storage = storage
        self.started = False

    def install(self, candidate: Path) -> None:
        """建立安全副本并安装候选数据库。

        此方法成功不代表业务恢复完成。
        调用者仍须完成数据库初始化和业务验证。
        """
        if self.started:
            raise RuntimeError("Restore already started")

        if any(
            path.exists()
            for path in (
                self.storage.journal,
                self.storage.safety,
                self.storage.staged,
            )
        ):
            raise RuntimeError(
                "Unresolved restore artifacts"
            )

        self.started = True
        self.storage.prepare(candidate)
        self.storage.install()

    def commit(self) -> None:
        """业务验证成功且连接状态安全后提交恢复。"""
        if not self.started:
            raise RuntimeError("Restore not started")

        self.storage.finish()
        self.started = False

    def rollback(self) -> None:
        """依据实际日志阶段恢复原数据库。

        回滚失败必须向上抛出，禁止伪造恢复成功。
        """
        if not self.started:
            return

        journal = self.storage.journal

        if not journal.exists():
            if (
                self.storage.safety.exists()
                or self.storage.staged.exists()
            ):
                raise RuntimeError(
                    "Untracked restore artifacts"
                )

            self.started = False
            return

        state = json.loads(
            journal.read_text(encoding="utf-8")
        )

        if state.get("version") != 1:
            raise RuntimeError(
                "Unknown restore journal version"
            )

        phase = state.get("phase")

        if phase == "finalized":
            raise RuntimeError(
                "Restore already finalized"
            )

        # preparing/prepared 阶段原库尚未替换；
        # replacing/installed 阶段由持久化日志驱动回滚。
        self.storage.recover_at_startup()
        self.started = False
