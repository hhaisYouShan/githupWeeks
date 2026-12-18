const KNOWN_REASON_TAGS = ['今日爆火', 'AI 爆火', '本周增长较快', 'AI 本周增长较快'];

type SummaryProjectInput = {
  name?: string;
  repoFullName?: string;
  githubUrl?: string;
  reason?: string;
  [key: string]: unknown;
};

type ProjectInput = {
  name: string;
  repoFullName: string;
  githubUrl: string;
  direction: string;
  reasonTags: string[];
  detailIntro: string;
  hotReason: string;
  painPoint: string;
  [key: string]: unknown;
};

type ReportInput = {
  reportDate: string;
  title: string;
  summary: {
    researchProjects: SummaryProjectInput[];
    sourceCodeProjects: SummaryProjectInput[];
    aiTrend: string;
  };
  rawMarkdown: string;
  projects: ProjectInput[];
  forceReplace?: boolean;
};

function normalizeWhitespace(value: string): string {
  return value.replace(/\s+/g, ' ').trim();
}

export function normalizeImportedText(value: string): string {
  if (!value) return '';

  const cleaned = value
    .replace(/\]\(https?:\/\/[^)]*\)/g, ' ')
    .replace(/\[\[?https?:\/\/[^\s",\]]+/g, ' ')
    .replace(/^\[+/, ' ')
    .replace(/\]+$/, ' ');

  return normalizeWhitespace(cleaned);
}

export function normalizeImportedGithubUrl(url: string, repoFullName = ''): string {
  const matched = url.match(/https?:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+/);
  if (matched) return matched[0];
  if (repoFullName) return `https://github.com/${repoFullName}`;
  return normalizeImportedText(url);
}

function normalizeProjectName(name: string, repoFullName: string): string {
  const normalized = normalizeImportedText(name);
  if (normalized) return normalized;
  return repoFullName.split('/').pop() || repoFullName;
}

export function normalizeReasonTags(tags: string[]): string[] {
  const normalized = tags
    .map((tag) => normalizeImportedText(tag))
    .map((tag) => KNOWN_REASON_TAGS.find((item) => tag.includes(item)) || tag)
    .filter(Boolean);

  return Array.from(new Set(normalized));
}

export function normalizeSummaryProject<T extends SummaryProjectInput>(project: T): T {
  return {
    ...project,
    name: normalizeProjectName(project.name || '', project.repoFullName || ''),
    githubUrl: normalizeImportedGithubUrl(project.githubUrl || '', project.repoFullName || ''),
    reason: normalizeImportedText((project.reason as string) || ''),
  };
}

export function normalizeImportProject<T extends ProjectInput>(project: T): T {
  return {
    ...project,
    name: normalizeProjectName(project.name, project.repoFullName),
    githubUrl: normalizeImportedGithubUrl(project.githubUrl, project.repoFullName),
    direction: normalizeImportedText(project.direction),
    reasonTags: normalizeReasonTags(project.reasonTags),
    detailIntro: normalizeImportedText(project.detailIntro),
    hotReason: normalizeImportedText(project.hotReason),
    painPoint: normalizeImportedText(project.painPoint),
  };
}

export function normalizeImportReport<T extends ReportInput>(report: T): T {
  return {
    ...report,
    summary: {
      researchProjects: (report.summary.researchProjects || []).map(normalizeSummaryProject),
      sourceCodeProjects: (report.summary.sourceCodeProjects || []).map(normalizeSummaryProject),
      aiTrend: normalizeImportedText(report.summary.aiTrend || ''),
    },
    projects: report.projects.map(normalizeImportProject),
  };
}
