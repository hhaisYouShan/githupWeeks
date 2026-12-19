# AI 业务开发进度

## 2026-12-19 第一批（PROJECT-CTRL 已授权）

工作分支：feat/weekly-ai。不得自行合并 master。

| 任务 | 状态 |
| --- | --- |
| 统一 AI Provider 接口 | 待实现核查 |
| DeepSeek Provider | 待实现核查 |
| Ollama Provider | 待实现核查 |
| 模型连接测试 | 待实现核查 |
| 模型配置查询、新增、更新、删除 | 待实现核查 |
| 默认模型选择 | 待实现核查 |
| API Key 安全存储及脱敏 | 待实现核查 |
| 超时及异常分类 | 待实现核查 |
| 自动化测试 | 待执行 |

## 实施约束及依赖

以冻结 PRD、数据库设计、API 契约及代码规范为准。复用现有 SQLite、统一异常、配置与系统 keyring 基础设施，不允许明文降级。拟由 BE-SYSTEM 负责通用凭证基础设施，BE-AI 负责 AI 模型凭证业务关联及脱敏；接口边界待双方确认。现有基础设施文档指出真实系统 keyring 可用性仍待验证。

## 实际进度

已建立专项分支，核查 README、基础设施、API 和业务进度文档。本次仅记录计划，尚未完成冻结契约及源码核查，未修改业务代码、API 或数据库。Pytest、Pyright 均未执行；Ruff lint/format 按总控要求延后。

## 恢复入口

核查本分支最新提交、冻结契约及 AI 模块实际代码，直接补齐第一批未完成业务；运行 Pytest 和 Pyright，更新本文件并随代码提交。第一批验收完成后进入 AI 项目介绍生成业务。

## 第一批实际代码增量

PROJECT-CTRL 已确认凭证职责边界，无需等待 BE-SYSTEM。新增 modules/settings/providers.py（06a0adffdf67fdd8ac4b9040e1d73d3955520b3a），实现统一协议、DeepSeek/OpenAI Compatible 与 Ollama HTTP 适配、普通及流式生成、连接探测及安全错误映射。AI-01/02/03/08 已有初步代码，AI-04 仅 Provider 层实现，尚未接入 API。AI-05/06/07/09 未完成。使用现有 httpx 依赖，未新增依赖或修改契约。待核查 base_url 约定、模型参数透传、总时限及取消语义、凭证和日志安全、真实 SDK/HTTP 选型与架构一致性。Pytest/Pyright 未运行，真实模型未验证。下一步直接实现模型配置持久化、Keyring 补偿、默认选择及路由接入，补充测试。不合并 master。

## 模型查询及草稿测试增量

新增 model_service.py（d7f0f223de267e22d3b87f1991312e0a108c8d33），复用 AiModelConfigs、AppSettings、Database、SecretStore；模型列表、详情、选择查询及草稿连接测试接入 settings.py（21f9a8044ec0b3827b1a6900807f9aa52ae8f6b9）。凭证固定掩码，草稿 keep 不允许跨服务地址复用旧凭证。未修改 Schema。待完成新增、更新、删除、默认选择写入、Keyring 补偿及测试；在途介绍任务关联和 selection revision 规则待核查。数据库未就绪路由保护及 URL 校验需复核。Pytest/Pyright/真实连接均未执行，用户本地验收。不合并 master。

## 模型写入及测试增量

cb639a12812a451df71ef987f2f12ff373f87c7e 实现新增、修改、删除、选择写入，使用 BEGIN IMMEDIATE、revision、在途保护、Keyring 新引用及回滚清理；b688f965c8c85ec829787c31a110e8f273645a28 接入四个写 API；e3a9854da0180f9368db5a6d5ea2c67bac17bc17 新增 Provider HTTP mock 测试。八个模型接口已有代码，未验收。未修改 Schema。遗留：旧凭证提交后清理失败可能导致已提交操作返回失败及孤立凭证，取消/崩溃补偿待完善；参数白名单及值类型、默认模型空值规则、禁用边界、SDK 选型需核对冻结设计；CRUD、revision、凭证失败及并发集成测试待补充。Pytest/Pyright 未运行，真实连接未验证。用户本地验收。暂不合并 master，不进入第二批。

## 全量开发授权后的增量

PROJECT-CTRL 授权连续五批，不等待逐批审核。ccdad2249df9d70625ae81f8337cd5b81e291395 增加 Provider 总时限与参数映射；c2dce11f72693cae8510cae0572e4ac431b566ac 增加数值参数校验及凭证清理失败日志（尚无持久化重试，孤立凭证风险未关闭）。c9f783e07f0448730c899fbb7f982c4705f20291、32d266c87ef2daa40310424cf7c9fde6f0bbd710 实现会话创建、列表、详情、模型切换及最近50条消息分页，复用 ORM。暂定会话页大小20，待核对契约；未实现删除、消息发送、上下文及生成任务。第二批介绍与第四批 SSE 尚未实现；本轮先完成独立会话基础以减少任务消费者依赖。参数范围、SDK 一致性、凭证恢复及模型管理测试仍待完成。所有测试 NOT_RUN，不合并 master。
