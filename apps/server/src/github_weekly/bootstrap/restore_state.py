"""恢复后的业务状态重建。

仅处理已安装的候选数据库，不启动后台 Worker，
不访问外部 Provider，不创建新的采集或生成任务。
"""

from uuid import UUID, uuid4

from sqlalchemy import select, text

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    AiModelConfigs,
    Tasks,
)
from github_weekly.modules.ai_chat import generation
from github_weekly.modules.ai_introduction import service as introductions
from github_weekly.modules.scheduler import periods
from github_weekly.modules.task import enrichment, queue


async def rebuild_restored_state(
    database: Database,
    now: int,
) -> tuple[UUID, list[str]]:
    """原子重建恢复后的运行状态。

    保留历史终态、历史内容及非敏感配置。
    不恢复旧的运行中任务或自动执行旧队列。
    """

    epoch = uuid4()
    missing_credentials: list[str] = []

    async with database.transaction(immediate=True) as session:
        # 恢复包可能来自曾经处于维护状态的数据库。
        # 当前维护由外层 Runtime 控制，数据库内部解除旧暂停，
        # 使恢复专用周期检查能够正常执行。
        await session.execute(
            text("""
                UPDATE system_state
                SET data_epoch = :epoch,
                    maintenance_mode = 0,
                    maintenance_reason = NULL,
                    scheduler_paused = 0,
                    updated_at = :now
                WHERE id = 1
            """),
            {
                "epoch": str(epoch),
                "now": now,
            },
        )

        # 恢复专用调度检查，不创建新的采集任务。
        await periods.schedule(
            session,
            now,
            "restore",
        )

        # 复用各模块既有的中断恢复逻辑。
        await enrichment.recover(session, now)
        await introductions.recover(session, now)
        await generation.recover(session)

        # 取消备份中的旧排队任务，避免 Worker 启动后
        # 立即执行历史采集、资料刷新或介绍生成。
        pending = (
            await session.scalars(
                select(Tasks).where(
                    Tasks.status == "queued"
                )
            )
        ).all()

        for task in pending:
            queue.finish(
                session,
                task,
                now,
                "cancelled",
                "数据库恢复后取消历史排队任务",
            )

        # 不允许仍有未处理的运行中任务。
        remaining = await session.scalar(
            select(Tasks.id)
            .where(Tasks.status == "running")
            .limit(1)
        )

        if remaining is not None:
            raise RuntimeError(
                "Unresolved running tasks after restore"
            )

        # 导出的备份不包含 GitHub Token 或模型 API Key。
        # 不尝试从当前系统 Keyring 自动关联历史凭证。
        missing_credentials.append("github_token")

        models = (
            await session.scalars(
                select(AiModelConfigs)
            )
        ).all()

        for model in models:
            if model.secret_ref is not None:
                raise RuntimeError(
                    "Unexpected credential reference in restored database"
                )

            # 历史连接测试不能证明恢复后的模型仍可连接。
            model.connection_status = "untested"
            model.tested_at = None

            if model.enabled and model.provider == "deepseek":
                missing_credentials.append(
                    f"ai_model:{model.id}"
                )

        await session.flush()

    return epoch, missing_credentials
