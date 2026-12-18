# GitHub Weekly

独立的 GitHub 周榜项目（Local-first），不兼容原日榜数据及业务。前端为 React + TypeScript + Vite，后端为 Python 3.13 + FastAPI + SQLite。

## 工程目录

```text
Makefile                        # 根目录工程任务入口
apps/
  web/                          # npm 独立前端工程
    src/services/generated/     # 按需生成的 OpenAPI、TS 类型及客户端
  server/                       # uv 独立 Python 工程
    src/github_weekly/
    migrations/
    tests/
    scripts/
docs/
  product/                      # 产品需求、追踪矩阵
  design/                       # 前端架构及 Demo 验收
  architecture/                 # 后端、数据库、接口及实施状态
  standards/                    # 工程与代码规范
```

## 本地开发

要求：GNU Make、Node.js 22 LTS（见 `.nvmrc`）、npm、uv、Python 3.13（`uv python install 3.13`）。

```sh
nvm use                         # 已安装 nvm 时使用；也可自行安装 Node.js 22
make setup                      # npm ci + uv sync --locked
make dev-server                 # 终端一：127.0.0.1:3001
make dev-web                    # 终端二：127.0.0.1:5173
```

仅开发 Mock 前端时，可以独立执行 `make setup-web` 和 `make dev-web`。实际 API 联调通过 Vite 的 `/api` 代理访问本地后端；前端是否使用正式 API 由业务模块实现决定，未完成的后端业务接口可能返回 501。禁止向 Mock 输入真实密钥。

```sh
make api-generate               # 按需导出实际 OpenAPI，再生成类型和客户端
make check-web                  # 类型检查、生产构建
make test-server                # pytest
make check-server               # 后端测试、Lint、格式、类型检查
make check                      # 生成契约并检查两端
make help
```

不使用根目录 npm workspace；前端独立提交 `apps/web/package-lock.json`，后端独立提交 `apps/server/uv.lock`。生成文件不纳入版本控制，手写模板及生成脚本纳入版本控制。依赖更新需分别在对应应用目录维护锁文件。

后端默认监听 loopback，运行数据独立于 Git。详见 [后端 README](apps/server/README.md)。

## 文档导航

- 产品：[PRD](docs/product/PRD-V1.md) · [页面需求](docs/product/page-requirements.md) · [需求追踪](docs/product/requirements-traceability.md) · [Demo 验收](docs/design/demo-checklist.md)
- 架构：[前端架构](docs/design/frontend-architecture.md) · [后端架构](docs/architecture/backend-architecture.md) · [数据库设计](docs/architecture/database-design.md) · [API 契约](docs/architecture/api-contract-v1.md)
- 规范：[后端代码规范](docs/standards/backend-coding-standard.md) · [前端代码规范](docs/design/frontend-architecture.md#前端代码规范已采纳)
- 进度：[基础工程](docs/architecture/backend-foundation-status.md) · [数据库](docs/architecture/database-implementation-status.md) · [API](docs/architecture/api-implementation-status.md) · [业务](docs/architecture/business-implementation-status.md) · [工程治理](docs/architecture/project-structure-governance.md)

工程治理验收不等于产品、业务及正式部署验收。
