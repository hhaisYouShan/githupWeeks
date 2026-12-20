# GitHub Weekly 前端架构设计

> **2026-12-20 受控需求修订（已确认）**：F10/P07-05 简化为数据管理：数据库信息、导出一致性备份、导入覆盖恢复。取消独立备份列表、详情、下载记录、自动周期备份及保留策略、独立预检/取消/进度接口；JSON/CSV 榜单导出移出一期。恢复前内部保护、完整性校验、失败回滚、崩溃恢复、密钥隔离及 B01～B10 保留。数据库升级前内部安全保护不属于用户自动备份功能。保留原需求编号，F10-02 改为数据库信息（复用 F09-09）；原独立预览改为本地文件选择与覆盖确认，服务端在导入请求内完成校验。目标 API 为 GET /api/v1/system/database、GET /api/v1/backup/export、POST /api/v1/backup/restore；后者 multipart file + confirm=true，成功验证后返回 200，失败返回统一错误；恢复期间复用系统状态及维护门禁，不新增进度 API。现有代码与历史测试记录不因文档修订而改变；旧范围描述如有冲突以本修订为准。


状态：设计基线，待实现及验收。依据 DEC-01～73，产品正式冻结后复核差异。独立分支 feat/weekly-frontend，不继承日榜业务、接口或数据。

## 技术栈
React 19、TypeScript strict、Vite、React Router、Zustand、TanStack Query、CSS Modules/CSS Variables、Lucide React、React Markdown（禁用原始 HTML，过滤 URL）、MSW、ESLint、Prettier、Vitest、Playwright。

## 工程边界
新版前端直接使用 apps/web，固定 Node.js 22 LTS，使用 npm 和独立 package-lock.json 安装、启动、构建。根目录 Makefile 统一编排，不使用 npm workspace。旧日榜工程及其业务代码、接口、数据不保留；实际清理尚待执行。保留新版周榜视觉参考。
src/app：路由、Provider、布局、全局错误边界。
src/shared：设计令牌、按钮、表单、弹窗、Toast、分页、空态、错误态、格式化。
src/domain：Repository ID、周期快照、采集执行、资料、介绍、会话、配置类型及纯业务函数。
src/services：接口契约与请求适配器；UI 不直接访问 fixtures。src/services/generated 存放按需生成的 OpenAPI、TypeScript 类型及客户端；模板与生成脚本纳入 Git，产物不提交。
src/mocks：固定样例、MSW handlers、异常场景及模拟时钟。
src/features：weekly、archive、search、favorites、project、assistant、collection、settings。
src/tests：领域规则、组件、路由和端到端测试。

## 路由
/ 默认最近成功榜单，独立展示当前周期；/weekly/:date 显式周期；/favorites；/search?q=；/project/:owner/:repo（内部以 Repository ID 关联，旧地址无歧义才解析）；/missing；/collection；/collection/:runId；/settings（五个设置分类）；未知路由404。详情内 README、上榜历史、AI 抽屉及会话列表。维护状态覆盖业务路由。

## 状态与交互
URL 保存可分享的筛选、搜索、分页；页面局部状态管理表单与展开；Zustand 管理主题、侧栏、全局通知、维护门禁及 AI 任务展示；Query 管理读取、失效及取消。读取使用查询键与 AbortSignal，过期响应不得覆盖当前状态。收藏按 ID 串行提交并失败回滚。设置草稿与已保存配置隔离，测试结果绑定草稿版本，站内离开三选项，站外原生保护。
周期、采集执行、资料、介绍、对话独立状态；介绍新鲜度独立。维护拒绝新业务操作，允许安全收尾及恢复必要系统操作；恢复成功清理查询及业务引用。模型按请求锁定，历史模型不可静默替换。
Mock 不访问真实采集、模型、数据库或 README；不得录入真实密钥。模拟流式、超时、失败、恢复和通知均明确标识。正式服务端负责权限、事务、任务调度及持久化，不由前端模拟结果证明。

## 视觉与验收
保留新版周榜 Demo 橙色品牌、顶部导航、可折叠归档、独立滚动内容、详情双栏。浅色/深色/系统主题，启动前初始化主题。键盘可达、可见焦点、弹窗焦点管理、禁用原因。五种桌面分辨率按 PRD 验收。
D01 基础工程与公共组件；D02～05 榜单归档搜索收藏；D06～07 详情与助手；D08～09 采集设置恢复；D10 验收。保留78项编号，未执行不得勾选。静态 Demo、正式前端、完整系统三级独立验收。


## 前端代码规范（已采纳）

### 工程目录与依赖边界
apps/web/src 下按业务领域组织：app/{layouts,providers,router}、features/{weekly,archive,search,favorites,project,assistant,collection,settings}、shared/{components,hooks,utils,constants,types}、domain、services、stores、mocks/{handlers,fixtures,scenarios}、styles、main.tsx；测试可置于 tests 或对应模块。业务模块按复杂度拆分 pages、components、hooks、types，不创建无用空目录。shared 不依赖业务模块；domain 保持纯业务逻辑；UI 通过 Hooks/Query 和 Service 获取数据，不直接读取 Mock fixtures 或调用 fetch。

### 命名
组件及类型 PascalCase（RepositoryCard.tsx、RepositorySnapshot）；页面以 Page 结尾；Hooks 使用 use 前缀；工具函数 camelCase；常量 UPPER_SNAKE_CASE；业务目录 kebab-case；CSS Modules 使用组件名.module.css；布尔变量使用 is/has/can/should；事件处理 handle 前缀，回调属性 on 前缀。

### 核心开发规则
| 编号 | 规则 |
| --- | --- |
| FE-01 | 按业务领域模块化，禁止 App 集中承载全部页面和业务逻辑。 |
| FE-02 | TypeScript strict；禁止无合理说明的 any、类型断言、ts-ignore。 |
| FE-03 | 页面组织、组件展示、Hooks 协调交互、领域层处理规则；职责单一。 |
| FE-04 | 按钮、弹窗、表单、分页、空态等统一复用公共组件。 |
| FE-05 | 使用设计令牌，不随意硬编码颜色、间距、圆角、层级。 |
| FE-06 | 区分局部、URL、全局及服务端状态，避免重复数据源。 |
| FE-07 | API 统一经 Service 管理，组件不直接调用 fetch 或 Mock。 |
| FE-08 | 覆盖加载、空态、失败、重试、禁用、异步竞争。 |
| FE-09 | 统一确认框、Toast、表单校验、操作反馈、键盘交互。 |
| FE-10 | 避免无效渲染、重复请求、内存泄漏、XSS、敏感信息泄露。 |
| FE-11 | 核心业务逻辑可测试，代码具备类型检查、Lint、测试及构建能力。 |

### 组件设计
Page 负责路由参数与组合；Component 负责 UI 与交互；Hooks 负责状态协调；Domain 负责领域模型与规则；Services 负责契约及请求。多个业务职责、独立状态机或大量数据处理应拆分，不设机械行数限制，不做无价值抽象。

### 状态管理
useState 管理局部状态，useReducer 管理复杂局部流程；React Router 管理搜索、筛选、排序、分页；Zustand 管理主题、侧栏、维护等全局客户端状态；TanStack Query 管理服务端数据；派生状态直接计算；LocalStorage 仅保存非敏感偏好（主题、侧栏宽度等）。禁止把所有状态放入 Zustand 或重复保存同一业务数据。

### 公共组件
基础：Button、Input、Select、Checkbox、Switch、Badge、Tooltip。
反馈：Dialog、ConfirmDialog、Toast、Loading、Skeleton、ErrorState、EmptyState。
展示：Table、Pagination、Tabs、Card、MarkdownRenderer、CodeBlock。
布局：AppLayout、Header、Sidebar、PageContainer、Drawer、SplitPanel。
统一实现并复用，不依赖具体业务或直接调用业务 API。

### CSS 与 UI
业务样式使用 CSS Modules；全局仅 Reset、设计令牌、基础排版。CSS Variables 统一颜色、间距、圆角及层级；初始建议主色 #e66b24、背景 #f6f7f9、表面 #ffffff、文字 #24272d、边框 #e3e5e9；间距 4/8/16/24/32px，圆角 4/8/12px，最终以用户验收的新版 Demo 为准。内联样式仅用于必要动态计算。明确滚动容器，避免无意义嵌套滚动。支持三种主题、语义标签、键盘操作、焦点管理及 PRD 五种桌面分辨率。

### API 与 Mock
业务页面 → TanStack Query/Hooks → Service/API Client → MSW 或真实后端。两种模式使用相同数据契约，切换不重写页面。Mock 覆盖正常、空数据、失败、超时、慢请求、重复操作、状态变化、流式响应和组合异常；明确模拟边界，不访问真实服务。

### 代码质量红线
禁止巨型 App、页面直连 fixtures、大量硬编码业务数据、重复公共组件、定时器伪造真实业务成功、忽略请求竞争和重复提交、吞异常或仅 console 报错、前端持久化密钥、遗留无用代码及旧日榜业务。未实际通过构建及类型检查不得声称开发完成。

### 现有初版整改
WeeklyDemo.tsx 按领域拆分并接入 React Router；weeklyMock 迁入 Service/MSW 契约；WeeklyUI.tsx 拆分独立组件；weekly-demo.css 拆分 CSS Modules 与设计令牌；按职责分离状态；重建 apps/web 工程及质量检查配置。以上是待执行整改，不代表已经完成。

本节采纳前端代码规范第 1～10 节，不新增第 11 节“提交与验收规范”，不强制 Conventional Commits 或新增固定提交命令流程。原 PRD 验收要求及既有架构中的验收边界保持不变。
