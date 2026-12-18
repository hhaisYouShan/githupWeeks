# API V1 生成客户端

首次使用，在仓库根目录执行 `make setup`，随后按需执行 `make api-generate`（亦可从 apps/web 执行 `npm run api:generate`）。

- FastAPI 路由是 OpenAPI 契约来源；Python 导出脚本检查 60 个 V1 operation ID。
- openapi-typescript 固定在前端 package.json 及 package-lock.json 中，不在生成时联网安装。
- openapi.json、schema.d.ts、client.ts、events.ts 为按需生成产物，不纳入 Git。
- client.ts.template、events.ts.template 为维护的传输适配器模板，复制到同名 .ts 文件后参与 TypeScript 检查。
- 不手动编辑生成文件；正式接口消费者引入生成模块前先执行生成。现有独立 Mock 工程不要求预先生成客户端。
- 开发联调通过 Vite /api 代理连接 127.0.0.1:3001；未完成业务仍可能返回 501。
