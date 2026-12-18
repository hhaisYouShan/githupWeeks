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

export interface GithubTrendingProject {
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
}

export interface ReportProjectItem extends GithubTrendingProject {
  reportProjectId: string;
  projectId: string;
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

export interface ImportReportBody {
  reportDate: string;
  title: string;
  summary: DailySummary;
  rawMarkdown: string;
  projects: GithubTrendingProject[];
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
