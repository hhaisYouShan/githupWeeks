# 系统管理业务开发进度

2026-12-20 复核 · BE-SYSTEM · `master` `0237fa7`

## 任务清单

| 编号 | 任务 | 状态 |
| --- | --- | --- |
| SYS-01-01 | 常规设置查询 | 基础场景已验证 |
| SYS-01-02 | 常规设置更新 | 基础场景已验证 |
| SYS-01-03 | 参数校验及 revision 并发控制 | 版本冲突和类型校验通过 |
| SYS-01-04 | 配置持久化及生效 | 部分完成，应用启动时恢复偏好待补 |
| SYS-01-05 | 采集规则查询 | 已接入，规则与概览一致 |
| SYS-01-06 | 系统状态及维护状态完善 | 部分完成，恢复流程待验 |
| SYS-02-01 | GitHub Token 配置查询 | 已验证，仅读取掩码 |
| SYS-02-02 | Token 新增、更新、清除 | 已验证，独立系统钥匙串 |
| SYS-02-03 | GitHub 连接测试 | 匿名实测通过，个人 Token 未实测 |
| SYS-02-04 | 凭证安全存储及脱敏 | 已验证基本存取、异常补偿和脱敏 |
| SYS-02-05 | 凭证失效及权限异常处理 | 模拟 401、403、限流及网络异常通过 |

## 已核对的契约及决策

- GET/PUT /settings/general；GET /settings/collection；GET /system/status；GET/PUT /settings/github；POST /settings/github/test（统一 /api/v1 前缀）。
- 常规设置及 GitHub 配置使用 revision；Token 操作为 keep/replace/clear；连接测试返回 draft_id，不保存草稿。
- 优先复用系统 keyring、数据库生命周期、维护门禁、统一错误及日志；禁止明文降级、日志或备份包含密钥。AI 模型配置归 BE-AI。
- 验收期间周六可采集，实际窗口于北京时间周日零点关闭。正式周六零点截止规则保留，等待项目负责人确认后恢复。
- 专项原计划由 PROJECT-CTRL 审核后推进备份恢复。当前代码已包含在 `master`，本次未开展备份恢复。

## 实际进度与测试

[GitHub 设置](../../apps/server/src/github_weekly/api/settings.py#L78)和采集规则共 4 个接口已接入。页面支持匿名、已保存 Token 和草稿测试，显示请求额度、重置时间和错误。清除须确认，未保存离开时可取消、放弃或保存后离开。

[设置集成测试](../../apps/server/tests/integration/test_github_settings.py) 19 项和[设置浏览器回归](../../apps/web/e2e/settings.spec.ts) 4 项通过。真实浏览器匿名访问 GitHub 成功。随机占位值仅用于独立系统钥匙串，已清除。完整运行结果见[验收记录](项目任务进度盘点-2026-12-19.md#测试与验收)。

## 遗留与恢复入口

真实账户授权、密钥替换后旧引用清理失败的补偿，以及恢复后的凭证检查尚待验证。周一自动触发仅进行了调度边界测试。
