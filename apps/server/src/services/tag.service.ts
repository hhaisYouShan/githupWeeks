import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

export const DEFAULT_PROJECT_TAGS = [
  { name: '重点关注', color: 'red', sort: 1 },
  { name: '值得学习', color: 'blue', sort: 2 },
  { name: '可用于产品', color: 'green', sort: 3 },
  { name: 'AI Agent', color: 'purple', sort: 4 },
  { name: 'LLM', color: 'geekblue', sort: 5 },
  { name: 'RAG', color: 'cyan', sort: 6 },
  { name: 'MCP', color: 'orange', sort: 7 },
  { name: 'Coding Agent', color: 'magenta', sort: 8 },
  { name: '前端工程', color: 'blue', sort: 9 },
  { name: 'DevTools', color: 'volcano', sort: 10 },
  { name: '后端架构', color: 'gold', sort: 11 },
  { name: '数据库', color: 'lime', sort: 12 },
  { name: '自动化', color: 'cyan', sort: 13 },
  { name: '部署', color: 'green', sort: 14 },
  { name: '数据处理', color: 'purple', sort: 15 },
  { name: '暂不关注', color: 'default', sort: 99 },
];

export const tagService = {
  async ensureDefaultTags() {
    for (const tag of DEFAULT_PROJECT_TAGS) {
      await prisma.tag.upsert({
        where: { name: tag.name },
        update: { color: tag.color, sort: tag.sort },
        create: { name: tag.name, color: tag.color, sort: tag.sort },
      });
    }
  },

  async getAll() {
    const tags = await prisma.tag.findMany({
      orderBy: { sort: 'asc' },
    });
    return tags.map((t) => ({
      id: t.id,
      name: t.name,
      color: t.color,
    }));
  },
};
