"""AI generation lifecycle; database ownership remains with the caller."""

import asyncio
from typing import Literal

from sqlalchemy import select

from github_weekly.bootstrap.runtime import Runtime
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import AiModelConfigs
from github_weekly.infrastructure.security.secrets import SecretStore
from github_weekly.modules.ai_chat import generation
from github_weekly.modules.ai_introduction import service as introductions
from github_weekly.modules.settings.model_service import ModelService
from github_weekly.shared.time import utc_ms


class AILifecycle:
    def __init__(self, database: Database, secrets: SecretStore, runtime: Runtime):
        self.database = database
        self.models = ModelService(database, secrets)
        self.chat = generation.ChatService(database, self.models)
        self.runtime = runtime
        self._stop = asyncio.Event()
        self._worker: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self.state: Literal['new', 'running', 'draining', 'failed', 'drained'] = 'new'
        self.chat.close_admission()
        self._missing: list[str] = []

    async def start(self) -> list[str]:
        """Recover persisted state and return IDs with missing referenced credentials."""
        async with self._lock:
            if self.state == 'running':
                return list(self._missing)
            if self.state != 'new':
                raise RuntimeError('AI lifecycle cannot be restarted; create a fresh instance')
            missing: list[str] = []
            async with self.database.transaction(immediate=True) as session:
                await generation.recover(session)
                await introductions.recover(session, utc_ms())
                for model in await session.scalars(select(AiModelConfigs)):
                    if model.secret_ref and not await self.models._key(model.secret_ref):
                        missing.append(model.id)
            self._worker = asyncio.create_task(
                introductions.worker(self.database, self.models, self.runtime, self._stop)
            )
            self._missing = missing
            self.chat = generation.ChatService(self.database, self.models)
            self.state = 'running'
            return list(missing)

    async def drain(self, timeout: float = 30.0) -> None:
        """Fail closed on timeout, cancellation or persistence failure."""
        async with asyncio.timeout(timeout):
            async with self._lock:
                if self.state == 'drained':
                    return
                self.state = 'draining'
                self.chat.close_admission()
                self._stop.set()
                try:
                    await self.chat.drain(timeout)
                    if self._worker is not None:
                        await asyncio.shield(self._worker)
                    await self.models.retire()
                    async with self.database.transaction(immediate=True) as session:
                        await introductions.recover(session, utc_ms())
                except BaseException:
                    self.state = 'failed'
                    raise
                self.state = 'drained'

    async def recover_original(self, timeout: float = 30.0) -> "AILifecycle":
        """After an aborted restore, drain old work before rebuilding on the same DB."""
        await self.drain(timeout)
        replacement = AILifecycle(self.database, self.models.secrets, self.runtime)
        await replacement.start()
        return replacement
