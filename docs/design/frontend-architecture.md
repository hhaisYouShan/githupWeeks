# GitHub Weekly 前端架构设计

状态：设计基线，待实现及验收。依据 DEC-01～73，产品正式冻结后复核差异。独立分支 feat/weekly-frontend，不继承日榜业务、接口或数据。

## 技术栈
React 19、TypeScript strict、Vite、React Router、Zustand、TanStack Query、CSS Modules/CSS Variables、Lucide React、React Markdown（禁用原始 HTML，过滤 URL）、MSW、Vitest、Playwright。

## 工程边界
新工程 apps/weekly-web 独立安装、启动、构建；旧工程暂保留，不参与运行。后续用户验收后再决定替换路径。
src/app：路由、Provider、布局、全局错误边界。
src/shared：设计令牌、按钮、表单、弹窗、Toast、分页、空态、错误态、格式化。
src/domain：Repository ID、周期快照、采集执行、资料、介绍、会话、配置类型及纯业务函数。
src/services：接口契约与请求适配器；UI 不直接访问 fixtures。
src/mocks：固定样例、MSW handlers、异常场景及模拟时钟。
src/features：weekly、archive、search、favorites、project、assistant、collection、settings。
src/tests：领域规则、组件、路由和端到端测试。

## 路由
/ 默认最近成功榜单，独立展示当前周期；/weekly/:date 显式周期；/favorites；/search?q=；/project/:owner/:repo（内部以 Repository ID 关联，旧地址无歧义才解析）；/missing；/collection；/collection/:runId；/settings（五个设置分类）；未知路由404。详情内 README、上榜历史、AI 抽屉及会话列表。维护状态覆盖业务路由。

## 状态与交互
URL 保存可分享的筛选、搜索、分页；页面局部状态管理表单与展开；Zustand 管理主题、侧栏、全局通知、维护门禁及 AI 任务展示；Query 管理读取、失效及取消。读取使用查询键与 AbortSignal，过期响应不得覆盖当前状态。收藏按 ID 串行提交并失败回滚。设置草稿与已保存配置隔离，测试结果绑定草稿版本，站内离开三选项，站外原生保护。
周期、采集执行、资料、介绍、备份、对话独立状态；介绍新鲜度独立。维护拒绝新业务操作，允许安全收尾及恢复必要系统操作；恢复成功清理查询及业务引用。模型按请求锁定，历史模型不可静默替换。
Mock 不访问真实采集、模型、数据库或 README；不得录入真实密钥。模拟流式、超时、失败、恢复和通知均明确标识。正式服务端负责权限、事务、任务调度及持久化，不由前端模拟结果证明。

## 视觉与验收
保留新版周榜 Demo 橙色品牌、顶部导航、可折叠归档、独立滚动内容、详情双栏。浅色/深色/系统主题，启动前初始化主题。键盘可达、可见焦点、弹窗焦点管理、禁用原因。五种桌面分辨率按 PRD 验收。
D01 基础工程与公共组件；D02～05 榜单归档搜索收藏；D06～07 详情与助手；D08～09 采集设置恢复；D10 验收。保留78项编号，未执行不得勾选。静态 Demo、正式前端、完整系统三级独立验收。
