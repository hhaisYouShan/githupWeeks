"""进程级维护门禁及运行目录。业务就绪由后续数据库初始化显式开启。"""

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID


@dataclass
class Runtime:
    ready: bool = False
    maintenance_reason: str | None = None
    data_epoch: UUID | None = None
    active_restore_id: UUID | None = None
    missing_credentials: list[str] = field(
        default_factory=list
    )

    def enter_maintenance(self, reason: str) -> None:
        self.maintenance_reason = reason
        self.ready = False

    def leave_maintenance(self) -> None:
        self.maintenance_reason = None
        # 退出维护不代表数据库已通过验证。


def prepare_directories(root: Path) -> None:
    for name in (
        "database",
        "backups/auto",
        "backups/manual",
        "recovery",
        "secrets",
        "logs",
        "runtime",
    ):
        (root / name).mkdir(parents=True, exist_ok=True, mode=0o700)


def verify_production_paths(root: Path) -> None:
    from tempfile import TemporaryFile

    from github_weekly.infrastructure.database.initialize import migration_config

    migration_config()
    for name in ("database", "runtime", "logs", "recovery"):
        try:
            with TemporaryFile(dir=root / name):
                pass
        except OSError as exc:
            raise RuntimeError(f"生产目录不可写: {root / name}") from exc
