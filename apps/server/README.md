# Python 后端工程

要求 Python 3.13、uv。推荐从仓库根目录执行 `make setup-server`、`make dev-server`。也可在 apps/server 内独立操作：

```sh
uv python install 3.13
uv sync --locked
uv run --locked uvicorn github_weekly.main:app --host 127.0.0.1 --port 3001 --workers 1
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright
```

存活接口 /api/system/health，OpenAPI /openapi.json。当前存在已定义但尚未实现的业务接口，基础服务启动不代表业务 ready。默认日志位置 ~/.github-weekly/logs，可通过 GHW_DATA_DIR 修改。诊断日志初始轮转 5MB、3份，后续按专项设计调整。禁止公开监听。依赖更新在本目录使用 uv lock 并提交 uv.lock。

## 数据库

数据库位于 GHW_DATA_DIR/database/github_weekly.sqlite3（默认 ~/.github-weekly/database/）。新库由服务启动流程初始化；已有库升级应先备份，按数据库设计执行显式迁移 `uv run --locked alembic upgrade head`。运行 `uv run --locked pytest tests/integration/test_database.py` 验证临时库。注意业务初始化、调度及恢复门禁仍有后续工作。

## 接口契约

从根目录执行 `make api-generate`，使用真实 FastAPI 路由导出 OpenAPI（不启动数据库），输出至 apps/web/src/services/generated。生成受前后端锁文件约束。具体接口进度见 [API 工程收尾状态](../../docs/architecture/api-implementation-status.md)。
