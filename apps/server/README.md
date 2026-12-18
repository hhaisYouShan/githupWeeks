# Python 后端基础工程

在 apps/server 执行：

```sh
uv sync
uv run uvicorn github_weekly.main:app --host 127.0.0.1 --port 3001 --workers 1
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

存活接口 /api/system/health，OpenAPI /openapi.json。当前 ready=false，尚未接入正式数据库、调度、业务接口及安全专项。uv.lock 需实际解析依赖后生成并提交；以上命令尚未运行验证。日志默认 ~/.github-weekly/logs，可通过 GHW_DATA_DIR 修改。诊断日志初始轮转 5MB、3份，后续按专项设计调整。禁止公开监听。

## 数据库

首次安装后执行 `uv run alembic upgrade head`，数据库位于 GHW_DATA_DIR/database/github_weekly.sqlite3。初始迁移仅用于新库；后续升级前备份流程尚未接入。运行 `uv run pytest tests/integration/test_database.py` 验证临时库。当前服务仍报告 ready=false，业务初始化与恢复门禁待实现。
