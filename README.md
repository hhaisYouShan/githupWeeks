# GitHub 每日开源榜单

查看每天 AI 整理的 GitHub 热门开源项目。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React + Vite + TypeScript + Ant Design + React Router |
| 后端 | Node.js + Express + TypeScript |
| 数据库 | SQLite + Prisma ORM |

## 项目结构

```
github-daily-board/
├── apps/
│   ├── web/                  # React 前端
│   │   └── src/
│   │       ├── api/          # API 请求封装
│   │       ├── components/   # FilterBar, DailySummary, ProjectCard
│   │       ├── pages/        # ReportPage, ImportPage
│   │       └── types/        # 类型定义
│   └── server/               # Node 后端
│       ├── prisma/           # Schema + seed
│       └── src/
│           ├── controllers/  # 请求处理
│           ├── routes/       # 路由定义
│           ├── services/     # 业务逻辑
│           └── types/        # 类型定义
├── package.json
└── README.md
```

## 快速启动

```bash
# 1. 安装所有依赖
npm install
npm --prefix apps/server install
npm --prefix apps/web install

# 2. 初始化数据库并写入种子数据
npm run db:migrate
npm run db:seed

# 3. 同时启动前后端
npm run dev
```

启动后：
- 前端：http://localhost:5173
- 后端 API：http://localhost:3001

## 导入日报

1. 访问 `/import` 页面
2. 选择日报日期
3. 粘贴 JSON 数据
4. 点击保存

日报 JSON 格式：

```json[
{
  "reportDate": "2026-06-27",
  "title": "GitHub 每日开源榜单",
  "summary": {
    "researchProjects": ["项目A", "项目B", "项目C"],
    "sourceCodeProjects": ["项目A", "项目B", "项目C"],
    "aiTrend": "今天 AI 开源趋势..."
  },
  "rawMarkdown": "AI 原始输出内容",
  "projects": [
    {
      "rank": 1,
      "name": "example-project",
      "repoFullName": "owner/example-project",
      "githubUrl": "https://github.com/owner/example-project",
      "direction": "AI Agent",
      "reasonTags": ["今日爆火", "AI 爆火"],
      "stars": 12000,
      "forks": 800,
      "detailIntro": "详情介绍，最少 50 字",
      "hotReason": "爆火原因",
      "painPoint": "问题痛点"
    }
  ]
}]
```

## API 接口

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/reports/dates` | 获取所有日报日期列表 |
| GET | `/api/reports/:reportDate` | 获取某天日报详情（含项目列表） |
| GET | `/api/reports/:reportDate/projects?tags=&directions=&keyword=` | 查询某天项目列表（支持筛选） |
| POST | `/api/reports/import` | 导入日报数据 |

## 数据库设计

3 张核心表：
- **reports** — 日报主表（按 reportDate 唯一）
- **projects** — 项目基础表（按 repoFullName 唯一，去重保存）
- **report_projects** — 日报项目快照表（每天的项目排名/Stars/标签数据）
