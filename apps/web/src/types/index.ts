export type ReasonTag =
  | '今日爆火'
  | '本周增长较快'
  | 'AI 爆火'
  | 'AI 本周增长较快';

export interface UserTag {
  id: string;
  name: string;
  color: string | null;
}

export interface SummaryProject {
  name: string;
  repoFullName: string;
  githubUrl: string;
  reason: string;
}

export interface DailySummary {
  researchProjects: SummaryProject[];
  sourceCodeProjects: SummaryProject[];
  aiTrend: string;
}

export interface ReportProjectItem {
  reportProjectId: string;
  projectId: string;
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
  isFavorite: boolean;
  userTags: UserTag[];
}

export interface DailyReport {
  id: string;
  reportDate: string;
  title: string;
  summary: DailySummary;
  projects: ReportProjectItem[];
}

export interface FavoriteProjectItem {
  projectId: string;
  name: string;
  repoFullName: string;
  githubUrl: string;
  isFavorite: boolean;
  userTags: UserTag[];
  latestSnapshot: {
    reportDate: string;
    rank: number;
    direction: string;
    reasonTags: string[];
    stars: number | null;
    forks: number | null;
    detailIntro: string;
    hotReason: string;
    painPoint: string;
  } | null;
}

export interface ProjectHistoryPoint {
  reportDate: string;
  rank: number;
  stars: number | null;
  forks: number | null;
}

export interface ReportImportVersion {
  id: string;
  title: string;
  importedAt: string;
  projectCount: number;
  isCurrent: boolean;
}

export interface ImportReportResult {
  success: boolean;
  reportDate: string;
  projectCount: number;
  importId: string;
  importedAt: string;
  currentUpdated: boolean;
  hasExistingCurrent: boolean;
}
