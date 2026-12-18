import { PrismaClient } from '@prisma/client';
import { tagService } from './tag.service';
import {
  normalizeImportedGithubUrl,
  normalizeImportedText,
  normalizeReasonTags,
} from '../utils/importSanitizer';

const prisma = new PrismaClient();

export const projectService = {
  async getHistory(projectId: string) {
    const snapshots = await prisma.reportProject.findMany({
      where: { projectId },
      include: {
        report: {
          select: { reportDate: true },
        },
      },
      orderBy: { report: { reportDate: 'asc' } },
    });

    return snapshots.map((snapshot) => ({
      reportDate: snapshot.report.reportDate,
      rank: snapshot.rank,
      stars: snapshot.stars,
      forks: snapshot.forks,
    }));
  },

  async favorite(projectId: string) {
    const project = await prisma.project.update({
      where: { id: projectId },
      data: { isFavorite: true, favoritedAt: new Date() },
    });
    return { projectId: project.id, isFavorite: project.isFavorite };
  },

  async unfavorite(projectId: string) {
    const project = await prisma.project.update({
      where: { id: projectId },
      data: { isFavorite: false, favoritedAt: null },
    });
    return { projectId: project.id, isFavorite: project.isFavorite };
  },

  async addTag(projectId: string, tagId: string) {
    await tagService.ensureDefaultTags();

    await prisma.projectTag.create({
      data: { projectId, tagId },
    });

    const tags = await prisma.projectTag.findMany({
      where: { projectId },
      include: { tag: true },
      orderBy: { tag: { sort: 'asc' } },
    });

    return {
      projectId,
      tags: tags.map((pt) => ({
        id: pt.tag.id,
        name: pt.tag.name,
        color: pt.tag.color,
      })),
    };
  },

  async removeTag(projectId: string, tagId: string) {
    await prisma.projectTag.deleteMany({
      where: { projectId, tagId },
    });

    const tags = await prisma.projectTag.findMany({
      where: { projectId },
      include: { tag: true },
      orderBy: { tag: { sort: 'asc' } },
    });

    return {
      projectId,
      tags: tags.map((pt) => ({
        id: pt.tag.id,
        name: pt.tag.name,
        color: pt.tag.color,
      })),
    };
  },

  async getFavorites(filters?: { tags?: string[]; directions?: string[]; keyword?: string }) {
    const favProjects = await prisma.project.findMany({
      where: { isFavorite: true },
      include: {
        projectTags: {
          include: { tag: true },
          orderBy: { tag: { sort: 'asc' } },
        },
      },
      orderBy: { favoritedAt: 'desc' },
    });

    const result = [];

    for (const project of favProjects) {
      const userTags = project.projectTags.map((pt) => ({
        id: pt.tag.id,
        name: pt.tag.name,
        color: pt.tag.color,
      }));

      const latestRp = await prisma.reportProject.findFirst({
        where: { projectId: project.id },
        include: { report: true },
        orderBy: { report: { reportDate: 'desc' } },
      });

      const latestSnapshot = latestRp
        ? {
            reportDate: latestRp.report.reportDate,
            rank: latestRp.rank,
            direction: normalizeImportedText(latestRp.direction),
            reasonTags: normalizeReasonTags(JSON.parse(latestRp.reasonTags)),
            stars: latestRp.stars,
            forks: latestRp.forks,
            detailIntro: normalizeImportedText(latestRp.detailIntro),
            hotReason: normalizeImportedText(latestRp.hotReason),
            painPoint: normalizeImportedText(latestRp.painPoint),
          }
        : null;

      result.push({
        projectId: project.id,
        name: normalizeImportedText(project.name),
        repoFullName: project.repoFullName,
        githubUrl: normalizeImportedGithubUrl(project.githubUrl, project.repoFullName),
        isFavorite: true,
        userTags,
        latestSnapshot,
      });
    }

    let filtered = result;

    if (filters?.tags && filters.tags.length > 0) {
      filtered = filtered.filter((p) =>
        p.userTags.some((t) => filters.tags!.includes(t.id))
      );
    }

    if (filters?.directions && filters.directions.length > 0) {
      filtered = filtered.filter(
        (p) => p.latestSnapshot && filters.directions!.includes(p.latestSnapshot.direction)
      );
    }

    if (filters?.keyword) {
      const kw = filters.keyword.toLowerCase();
      filtered = filtered.filter(
        (p) =>
          p.name.toLowerCase().includes(kw) ||
          p.repoFullName.toLowerCase().includes(kw) ||
          (p.latestSnapshot?.detailIntro || '').toLowerCase().includes(kw) ||
          (p.latestSnapshot?.hotReason || '').toLowerCase().includes(kw) ||
          (p.latestSnapshot?.painPoint || '').toLowerCase().includes(kw)
      );
    }

    return filtered;
  },

  async getUserTagsForProject(projectId: string) {
    const tags = await prisma.projectTag.findMany({
      where: { projectId },
      include: { tag: true },
      orderBy: { tag: { sort: 'asc' } },
    });
    return tags.map((pt) => ({
      id: pt.tag.id,
      name: pt.tag.name,
      color: pt.tag.color,
    }));
  },
};
