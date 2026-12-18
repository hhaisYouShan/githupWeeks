import axios from 'axios';
import type {
  DailyReport,
  UserTag,
  FavoriteProjectItem,
  ProjectHistoryPoint,
  ImportReportResult,
  ReportImportVersion,
} from '../types';

const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
});

export async function getReportDates(): Promise<string[]> {
  const res = await api.get<{ data: string[] }>('/reports/dates');
  return res.data.data;
}

export async function getReportByDate(reportDate: string): Promise<DailyReport> {
  const res = await api.get<{ data: DailyReport }>(`/reports/${reportDate}`);
  return res.data.data;
}

export async function getTags(): Promise<UserTag[]> {
  const res = await api.get<{ data: UserTag[] }>('/tags');
  return res.data.data;
}

export async function favoriteProject(projectId: string): Promise<{ projectId: string; isFavorite: boolean }> {
  const res = await api.post(`/projects/${projectId}/favorite`);
  return res.data.data;
}

export async function unfavoriteProject(projectId: string): Promise<{ projectId: string; isFavorite: boolean }> {
  const res = await api.delete(`/projects/${projectId}/favorite`);
  return res.data.data;
}

export async function addProjectTag(
  projectId: string,
  tagId: string
): Promise<{ projectId: string; tags: UserTag[] }> {
  const res = await api.post(`/projects/${projectId}/tags`, { tagId });
  return res.data.data;
}

export async function removeProjectTag(
  projectId: string,
  tagId: string
): Promise<{ projectId: string; tags: UserTag[] }> {
  const res = await api.delete(`/projects/${projectId}/tags/${tagId}`);
  return res.data.data;
}

export async function getFavorites(params?: {
  tags?: string;
  directions?: string;
  keyword?: string;
}): Promise<FavoriteProjectItem[]> {
  const res = await api.get<{ data: FavoriteProjectItem[] }>('/projects/favorites', { params });
  return res.data.data;
}

export async function getProjectHistory(projectId: string): Promise<ProjectHistoryPoint[]> {
  const res = await api.get<{ data: ProjectHistoryPoint[] }>(`/projects/${projectId}/history`);
  return res.data.data;
}

export async function importReport(data: {
  reportDate: string;
  title: string;
  summary: {
    researchProjects: string[];
    sourceCodeProjects: string[];
    aiTrend: string;
  };
  rawMarkdown: string;
  projects: Array<{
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
  }>;
  forceReplace?: boolean;
}): Promise<ImportReportResult> {
  const res = await api.post<{ data: ImportReportResult }>('/reports/import', data);
  return res.data.data;
}

export async function getReportImportVersions(reportDate: string): Promise<ReportImportVersion[]> {
  const res = await api.get<{ data: ReportImportVersion[] }>(`/reports/${reportDate}/imports`);
  return res.data.data;
}

export async function applyReportImportVersion(reportDate: string, importId: string): Promise<{
  reportId: string;
  importId: string;
  projectCount: number;
  importedAt: string;
}> {
  const res = await api.post<{ data: {
    reportId: string;
    importId: string;
    projectCount: number;
    importedAt: string;
  } }>(`/reports/${reportDate}/imports/${importId}/apply`);
  return res.data.data;
}
