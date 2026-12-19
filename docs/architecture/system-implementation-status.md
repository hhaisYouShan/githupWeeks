# 系统管理业务开发进度

更新：2026-12-19；负责人 BE-SYSTEM；分支 feat/weekly-system；审核 PROJECT-CTRL。

## 任务清单

| 编号 | 任务 | 状态 |
| --- | --- | --- |
| SYS-01-01 | 常规设置查询 | 待实现 |
| SYS-01-02 | 常规设置更新 | 待实现 |
| SYS-01-03 | 参数校验及 revision 并发控制 | 待实现 |
| SYS-01-04 | 配置持久化及生效 | 待实现 |
| SYS-01-05 | 采集规则查询 | 待实现 |
| SYS-01-06 | 系统状态及维护状态完善 | 待核查 |
| SYS-02-01 | GitHub Token 配置查询 | 待实现 |
| SYS-02-02 | Token 新增、更新、清除 | 待实现 |
| SYS-02-03 | GitHub 连接测试 | 待实现 |
| SYS-02-04 | 凭证安全存储及脱敏 | 待实现 |
| SYS-02-05 | 凭证失效及权限异常处理 | 待实现 |

## 已核对的契约及决策

- GET/PUT /settings/general；GET /settings/collection；GET /system/status；GET/PUT /settings/github；POST /settings/github/test（统一 /api/v1 前缀）。
- 常规设置及 GitHub 配置使用 revision；Token 操作为 keep/replace/clear；连接测试返回 draft_id，不保存草稿。
- 优先复用系统 keyring、数据库生命周期、维护门禁、统一错误及日志；禁止明文降级、日志或备份包含密钥。AI 模型配置归 BE-AI。
- 临时周六采集验收规则保持现状，不固化、不自行恢复；正式契约的采集规则不擅自修改，实际调度与展示一致性需核对。
- 不合并 master；两批完成后由 PROJECT-CTRL 审核，再进入备份恢复。

## 实际进度与测试

已创建专项分支，读取 README、相关 API 契约片段、基础工程及业务进度、API 实现进度和后端代码规范。尚未完成 PRD、数据库设计、总体架构及实际代码核查。此次仅提交计划，无业务代码、API 或数据库变更。

Pytest：未执行；Pyright：未执行；真实 GitHub 连接及系统 keyring：未验证。Ruff Lint/Format 不属于本次阶段性审核。

## 遗留与恢复入口

先核查最新 master 与专项分支差异、完整冻结需求及现有 settings 路由、DTO、数据库配置实体、凭证适配器和维护门禁，再实现 SYS-01 与 SYS-02。验证 revision 冲突、参数边界、凭证写入失败一致性、脱敏、草稿不落库、网络超时及权限错误；使用独立测试数据库。执行 pytest 与 pyright 后记录实际结果及提交引用。备份恢复暂未启动。
