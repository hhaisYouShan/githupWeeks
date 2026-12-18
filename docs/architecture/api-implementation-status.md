# API 工程收尾状态

- API-04/05：真实 FastAPI 导出脚本及固定版本 TypeScript 生成命令；工程治理已实际生成（60 个 V1 operation ID），生成产物按需创建、不提交。
- API-06：类型化 fetch、multipart、下载、SSE 客户端适配器；已生成类型并通过 TypeScript 类型检查与前端构建；业务调用与端到端行为尚待验证。
- API-07：示例见下。
- API-08：错误码目录已定义，业务错误映射待对应模块实现。
- API-09：SSE MIME 与 EventData OpenAPI 扩展；服务端流逻辑仍未实现。
- API-10/11：契约测试及 CI 生成检查；契约测试与生成检查已在工程治理专项实际执行通过；前端逐页对接审查待完成。
- API-12：候选契约，未正式冻结。

## 示例

GET /api/v1/system/status 返回 Envelope，data 包含 ready、maintenance_mode、data_epoch 等。
GET /api/v1/weekly?appearance=all&sort=rank：未接入业务时返回 501：
`{"error":{"code":"NOT_IMPLEMENTED","message":"接口契约已定义，业务尚未实现","details":{}},"data_epoch":null}`
POST /api/v1/restores/preview：multipart/form-data，字段 file。
SSE event: snapshot/delta/status/terminal/reset/heartbeat；data 为 EventData JSON，id 为不透明游标。
delta 仅追加；snapshot 替换当前内容；reset 清除旧代次状态并重新查询；terminal 后查询持久化状态；heartbeat 不改变业务状态。断线不等于停止生成。
