# 根目录仅负责工程任务编排，不参与任一应用依赖解析。
.DEFAULT_GOAL := help

.PHONY: help check-node check-python setup setup-web setup-server dev-web dev-web-remote dev-server \
        build-web typecheck-web api-generate test-server lint-server format-check-server \
        typecheck-server check-web check-server check

help:
	@printf '%s\n' 'make setup                 安装前后端锁定依赖' \
	  'make dev-web               启动 Vite 前端（5173）' \
	  'make dev-web-remote        启动前端（5174，正式服务器可读写）' \
	  'make dev-server            启动 FastAPI 后端（3001）' \
	  'make api-generate          导出 OpenAPI 并生成 TypeScript 客户端' \
	  'make check-web             前端类型检查、构建' \
	  'make check-server          后端测试、Lint、格式及类型检查' \
	  'make check                 生成契约并检查前后端'

check-node:
	@node -e "if (process.versions.node.split('.')[0] !== '22') { console.error('Node.js 22 LTS is required; use nvm use.'); process.exit(1) }"

check-python:
	@cd apps/server && uv python find 3.13

setup: setup-web setup-server

setup-web: check-node
	cd apps/web && npm ci

setup-server: check-python
	cd apps/server && uv sync --locked

dev-web: check-node
	cd apps/web && npm run dev

dev-web-remote: check-node
	cd apps/web && npm run dev -- --mode remote

dev-server: check-python
	cd apps/server && uv run --locked uvicorn github_weekly.main:app --host 127.0.0.1 --port 3001 --workers 1

build-web: check-node
	cd apps/web && npm run build

typecheck-web: check-node
	cd apps/web && npm run typecheck

api-generate: check-node check-python
	cd apps/web && npm run api:generate

test-server: check-python
	cd apps/server && uv run --locked pytest

lint-server: check-python
	cd apps/server && uv run --locked ruff check .

format-check-server: check-python
	cd apps/server && uv run --locked ruff format --check .

typecheck-server: check-python
	cd apps/server && uv run --locked pyright

check-web: typecheck-web build-web

check-server: test-server lint-server format-check-server typecheck-server

# 按顺序生成，再检查；在 make -j 下也不让生成与前端检查竞争。
check:
	$(MAKE) api-generate
	$(MAKE) check-web
	$(MAKE) check-server

# Only explicit release targets contact the deployment host.
RELEASE_TARGETS := deploy-verify deploy-web deploy-api deploy-all deploy-status deploy-history \
 deploy-protect deploy-unprotect deploy-clean rollback-web rollback-api \
 db-status db-backup db-upgrade
.PHONY: $(RELEASE_TARGETS)
export VERSION CONFIRM SERVICE
$(RELEASE_TARGETS):
	@python3 deploy/scripts/publish.py $@
