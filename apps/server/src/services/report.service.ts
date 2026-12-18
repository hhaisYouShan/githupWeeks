import { Prisma, PrismaClient } from '@prisma/client';
import {
  normalizeImportedGithubUrl,
  normalizeImportedText,
  normalizeImportProject,
  normalizeImportReport,
  normalizeReasonTags,
  normalizeSummaryProject,
} from '../utils/importSanitizer';

const prisma = new PrismaClient();

type ImportProjectInput = {
  rank: number;
  name: string;
  repoFullName: string;
  githubUrl: string;
  direction: string;
  reasonTags: string[];
  stars: number | null;
  forks: number | null;
  detailIntro: string;
  hotReason: string;
  painPoint: string;
};

type ImportReportInput = {
  reportDate: string;
  title: string;
  summary: {
    researchProjects: Array<{
      name?: string;
      repoFullName?: string;
      githubUrl?: string;
      reason?: string;
      [key: string]: unknown;
    }>;
    sourceCodeProjects: Array<{
      name?: string;
      repoFullName?: string;
      githubUrl?: string;
      reason?: string;
      [key: string]: unknown;
    }>;
    aiTrend: string;
  };
  rawMarkdown: string;
  projects: ImportProjectInput[];
  forceReplace?: boolean;
};

function extractUrl(s: string): string {
  if (!s) return s;
  const m = s.match(/\]\(([^)]+)\)/);
  return m ? m[1] : s;
}

function mapProjectWithUserData(
  rp: {
    rank: number;
    direction: string;
    reasonTags: string;
    stars: number | null;
    forks: number | null;
    detailIntro: string;
    hotReason: string;
    painPoint: string;
    id: string;
    projectId: string;
    project: {
      id: string;
      name: string;
      repoFullName: string;
      githubUrl: string;
      isFavorite: boolean;
      projectTags?: Array<{ tag: { id: string; name: string; color: string | null } }>;
    };
  },
  userTagsMap?: Map<string, { id: string; name: string; color: string | null }[]>
) {
  const tags = userTagsMap
    ? userTagsMap.get(rp.projectId) || []
    : (rp.project.projectTags || []).map((pt) => ({
        id: pt.tag.id,
        name: pt.tag.name,
        color: pt.tag.color,
      }));

  return {
    reportProjectId: rp.id,
    projectId: rp.projectId,
    rank: rp.rank,
    name: normalizeImportedText(rp.project.name),
    repoFullName: rp.project.repoFullName,
    githubUrl: normalizeImportedGithubUrl(extractUrl(rp.project.githubUrl), rp.project.repoFullName),
    direction: normalizeImportedText(rp.direction),
    reasonTags: normalizeReasonTags(JSON.parse(rp.reasonTags)),
    stars: rp.stars,
    forks: rp.forks,
    detailIntro: normalizeImportedText(rp.detailIntro),
    hotReason: normalizeImportedText(rp.hotReason),
    painPoint: normalizeImportedText(rp.painPoint),
    isFavorite: rp.project.isFavorite,
    userTags: tags,
  };
}

function buildSummaryData(summary: ImportReportInput['summary']) {
  return {
    researchProjects: JSON.stringify(
      ((summary.researchProjects as any[]) || []).map(normalizeSummaryProject)
    ),
    sourceCodeProjects: JSON.stringify(
      ((summary.sourceCodeProjects as any[]) || []).map(normalizeSummaryProject)
    ),
    aiTrend: summary.aiTrend,
  };
}

async function createImportVersion(
  tx: Prisma.TransactionClient,
  reportId: string,
  data: ImportReportInput
) {
  const summaryData = buildSummaryData(data.summary);
  const rawMarkdown = data.rawMarkdown || JSON.stringify(data, null, 2);

  const reportImport = await tx.reportImport.create({
    data: {
      reportId,
      title: data.title,
      rawMarkdown,
      ...summaryData,
    },
  });

  for (const sourceProject of data.projects) {
    const p = normalizeImportProject(sourceProject);
    const project = await tx.project.upsert({
      where: { repoFullName: p.repoFullName },
      create: {
        repoFullName: p.repoFullName,
        name: p.name,
        githubUrl: normalizeImportedGithubUrl(p.githubUrl, p.repoFullName),
      },
      update: {
        name: p.name,
        githubUrl: normalizeImportedGithubUrl(p.githubUrl, p.repoFullName),
      },
    });

    await tx.reportImportProject.create({
      data: {
        reportImportId: reportImport.id,
        projectId: project.id,
        rank: p.rank,
        direction: normalizeImportedText(p.direction),
        reasonTags: JSON.stringify(normalizeReasonTags(p.reasonTags)),
        stars: p.stars,
        forks: p.forks,
        detailIntro: normalizeImportedText(p.detailIntro),
        hotReason: normalizeImportedText(p.hotReason),
        painPoint: normalizeImportedText(p.painPoint),
      },
    });
  }

  return reportImport;
}

async function ensureCurrentImportSnapshot(
  tx: Prisma.TransactionClient,
  reportId: string
) {
  const report = await tx.report.findUnique({
    where: { id: reportId },
    include: {
      reportProjects: true,
    },
  });

  if (!report || report.currentImportId) {
    return report?.currentImportId ?? null;
  }

  const reportImport = await tx.reportImport.create({
    data: {
      reportId: report.id,
      title: report.title,
      rawMarkdown: report.rawMarkdown,
      researchProjects: report.researchProjects,
      sourceCodeProjects: report.sourceCodeProjects,
      aiTrend: report.aiTrend,
    },
  });

  for (const p of report.reportProjects) {
    await tx.reportImportProject.create({
      data: {
        reportImportId: reportImport.id,
        projectId: p.projectId,
        rank: p.rank,
        direction: p.direction,
        reasonTags: p.reasonTags,
        stars: p.stars,
        forks: p.forks,
        detailIntro: p.detailIntro,
        hotReason: p.hotReason,
        painPoint: p.painPoint,
      },
    });
  }

  await tx.report.update({
    where: { id: report.id },
    data: {
      currentImportId: reportImport.id,
    },
  });

  return reportImport.id;
}

async function applyImportVersion(
  tx: Prisma.TransactionClient,
  reportDate: string,
  reportImportId: string
) {
  const report = await tx.report.findUnique({
    where: { reportDate },
  });

  if (!report) {
    throw new Error(`Report ${reportDate} not found`);
  }

  const reportImport = await tx.reportImport.findFirst({
    where: {
      id: reportImportId,
      reportId: report.id,
    },
    include: {
      importProjects: true,
    },
  });

  if (!reportImport) {
    throw new Error(`Import version ${reportImportId} not found for ${reportDate}`);
  }

  await tx.reportProject.deleteMany({
    where: { reportId: report.id },
  });

  for (const p of reportImport.importProjects) {
    await tx.reportProject.create({
      data: {
        reportId: report.id,
        projectId: p.projectId,
        rank: p.rank,
        direction: p.direction,
        reasonTags: p.reasonTags,
        stars: p.stars,
        forks: p.forks,
        detailIntro: p.detailIntro,
        hotReason: p.hotReason,
        painPoint: p.painPoint,
      },
    });
  }

  await tx.report.update({
    where: { id: report.id },
    data: {
      title: reportImport.title,
      rawMarkdown: reportImport.rawMarkdown,
      researchProjects: reportImport.researchProjects,
      sourceCodeProjects: reportImport.sourceCodeProjects,
      aiTrend: reportImport.aiTrend,
      currentImportId: reportImport.id,
    },
  });

  return {
    reportId: report.id,
    importId: reportImport.id,
    projectCount: reportImport.importProjects.length,
    importedAt: reportImport.createdAt,
  };
}

export const reportService = {
  async getDates(): Promise<string[]> {
    const reports = await prisma.report.findMany({
      select: { reportDate: true },
      orderBy: { reportDate: 'desc' },
    });
    return reports.map((r) => r.reportDate);
  },

  async getByDate(reportDate: string) {
    const report = await prisma.report.findUnique({
      where: { reportDate },
      include: {
        reportProjects: {
          include: {
            project: {
              include: {
                projectTags: {
                  include: { tag: true },
                  orderBy: { tag: { sort: 'asc' } },
                },
              },
            },
          },
          orderBy: { rank: 'asc' },
        },
      },
    });

    if (!report) return null;

    return {
      id: report.id,
      reportDate: report.reportDate,
      title: report.title,
      summary: {
        researchProjects: (report.researchProjects
          ? JSON.parse(report.researchProjects)
          : []).map(normalizeSummaryProject),
        sourceCodeProjects: (report.sourceCodeProjects
          ? JSON.parse(report.sourceCodeProjects)
          : []).map(normalizeSummaryProject),
        aiTrend: normalizeImportedText(report.aiTrend || ''),
      },
      projects: report.reportProjects.map((rp) => mapProjectWithUserData(rp)),
    };
  },

  async getProjects(
    reportDate: string,
    filters?: { tags?: string[]; directions?: string[]; keyword?: string }
  ) {
    const dateWhere = { report: { reportDate } };

    const reportProjects = await prisma.reportProject.findMany({
      where: dateWhere,
      include: {
        project: {
          include: {
            projectTags: {
              include: { tag: true },
              orderBy: { tag: { sort: 'asc' } },
            },
          },
        },
      },
      orderBy: { rank: 'asc' },
    });

    let projects = reportProjects.map((rp) => mapProjectWithUserData(rp));

    if (filters?.tags && filters.tags.length > 0) {
      projects = projects.filter((p) =>
        p.reasonTags.some((t: string) => filters.tags!.includes(t))
      );
    }

    if (filters?.directions && filters.directions.length > 0) {
      projects = projects.filter((p) => filters.directions!.includes(p.direction));
    }

    if (filters?.keyword) {
      const kw = filters.keyword.toLowerCase();
      projects = projects.filter(
        (p) =>
          p.name.toLowerCase().includes(kw) ||
          p.repoFullName.toLowerCase().includes(kw) ||
          p.direction.toLowerCase().includes(kw) ||
          p.detailIntro.toLowerCase().includes(kw) ||
          p.hotReason.toLowerCase().includes(kw) ||
          p.painPoint.toLowerCase().includes(kw)
      );
    }

    return projects;
  },

  async getImportVersions(reportDate: string) {
    const existing = await prisma.report.findUnique({
      where: { reportDate },
      select: { id: true, currentImportId: true },
    });

    if (!existing) return null;

    if (!existing.currentImportId) {
      await prisma.$transaction(async (tx) => {
        await ensureCurrentImportSnapshot(tx, existing.id);
      });
    }

    const report = await prisma.report.findUnique({
      where: { reportDate },
      include: {
        reportImports: {
          include: {
            _count: {
              select: {
                importProjects: true,
              },
            },
          },
          orderBy: { createdAt: 'desc' },
        },
      },
    });

    if (!report) return null;

    return report.reportImports.map((item) => ({
      id: item.id,
      title: item.title,
      importedAt: item.createdAt,
      projectCount: item._count.importProjects,
      isCurrent: report.currentImportId === item.id,
    }));
  },

  async importReport(data: ImportReportInput) {
    return prisma.$transaction(async (tx) => {
      const normalizedData = normalizeImportReport(data);

      const existingReport = await tx.report.findUnique({
        where: { reportDate: data.reportDate },
      });

      if (existingReport) {
        await ensureCurrentImportSnapshot(tx, existingReport.id);
      }

      const summaryData = buildSummaryData(normalizedData.summary);
      const rawMarkdown = data.rawMarkdown || JSON.stringify(data, null, 2);

      const report = existingReport
        ? existingReport
        : await tx.report.create({
            data: {
              reportDate: normalizedData.reportDate,
              title: normalizedData.title,
              rawMarkdown,
              ...summaryData,
            },
          });

      const reportImport = await createImportVersion(tx, report.id, normalizedData);

      const shouldApply = !existingReport || Boolean(data.forceReplace);
      if (shouldApply) {
        await applyImportVersion(tx, normalizedData.reportDate, reportImport.id);
      }

      return {
        success: true,
        reportDate: normalizedData.reportDate,
        projectCount: normalizedData.projects.length,
        importId: reportImport.id,
        importedAt: reportImport.createdAt,
        currentUpdated: shouldApply,
        hasExistingCurrent: Boolean(existingReport),
      };
    });
  },

  async applyImportVersion(reportDate: string, importId: string) {
    return prisma.$transaction(async (tx) => {
      return applyImportVersion(tx, reportDate, importId);
    });
  },
};
