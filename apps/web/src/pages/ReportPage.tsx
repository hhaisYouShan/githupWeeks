import { useState, useEffect, useMemo, useCallback } from 'react';
import { Empty, Button, Skeleton, Card } from 'antd';
import { useNavigate } from 'react-router-dom';
import { PlusOutlined } from '@ant-design/icons';
import PageHeader from '../components/PageHeader';
import FilterBar from '../components/FilterBar';
import DailySummary from '../components/DailySummary';
import ProjectCard from '../components/ProjectCard';
import ProjectHistoryModal from '../components/ProjectHistoryModal';
import { getReportDates, getReportByDate, getTags, getProjectHistory } from '../api';
import type { DailyReport, UserTag, ProjectHistoryPoint, ReportProjectItem } from '../types';

export default function ReportPage() {
  const navigate = useNavigate();
  const [dates, setDates] = useState<string[]>([]);
  const [report, setReport] = useState<DailyReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [datesLoading, setDatesLoading] = useState(true);
  const [allTags, setAllTags] = useState<UserTag[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyProjectName, setHistoryProjectName] = useState('');
  const [history, setHistory] = useState<ProjectHistoryPoint[]>([]);

  const [reportDate, setReportDate] = useState('');
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [selectedDirections, setSelectedDirections] = useState<string[]>([]);
  const [keyword, setKeyword] = useState('');
  const [selectedUserTags, setSelectedUserTags] = useState<string[]>([]);
  const [favoriteStatus, setFavoriteStatus] = useState<'all' | 'favorite' | 'unfavorite'>('all');

  useEffect(() => {
    getReportDates()
      .then((d) => {
        setDates(d);
        if (d.length > 0) {
          setReportDate(d[0]);
        }
      })
      .catch(() => {})
      .finally(() => setDatesLoading(false));

    getTags()
      .then((t) => setAllTags(t))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!reportDate) return;
    setLoading(true);
    getReportByDate(reportDate)
      .then((r) => setReport(r))
      .catch(() => setReport(null))
      .finally(() => setLoading(false));
  }, [reportDate]);

  const filteredProjects = useMemo(() => {
    if (!report) return [];
    let projects = report.projects;

    if (selectedTags.length > 0) {
      projects = projects.filter((p) =>
        p.reasonTags.some((t) => selectedTags.includes(t))
      );
    }

    if (selectedUserTags.length > 0) {
      projects = projects.filter((p) =>
        p.userTags.some((t) => selectedUserTags.includes(t.id))
      );
    }

    if (selectedDirections.length > 0) {
      projects = projects.filter((p) =>
        selectedDirections.includes(p.direction)
      );
    }

    if (favoriteStatus === 'favorite') {
      projects = projects.filter((p) => p.isFavorite);
    } else if (favoriteStatus === 'unfavorite') {
      projects = projects.filter((p) => !p.isFavorite);
    }

    if (keyword.trim()) {
      const kw = keyword.toLowerCase();
      projects = projects.filter(
        (p) =>
          p.name.toLowerCase().includes(kw) ||
          p.repoFullName.toLowerCase().includes(kw) ||
          p.direction.toLowerCase().includes(kw) ||
          p.detailIntro.toLowerCase().includes(kw) ||
          p.hotReason.toLowerCase().includes(kw) ||
          p.painPoint.toLowerCase().includes(kw) ||
          p.userTags.some((t) => t.name.toLowerCase().includes(kw))
      );
    }

    return projects;
  }, [report, selectedTags, selectedUserTags, selectedDirections, favoriteStatus, keyword]);

  const handleDateChange = (date: string) => {
    setReportDate(date);
    setSelectedTags([]);
    setSelectedUserTags([]);
    setSelectedDirections([]);
    setFavoriteStatus('all');
    setKeyword('');
  };

  const handleReset = () => {
    setSelectedTags([]);
    setSelectedUserTags([]);
    setSelectedDirections([]);
    setFavoriteStatus('all');
    setKeyword('');
  };

  const handleFavoriteChange = useCallback((projectId: string, isFavorite: boolean) => {
    setReport((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        projects: prev.projects.map((p) =>
          p.projectId === projectId ? { ...p, isFavorite } : p
        ),
      };
    });
  }, []);

  const handleTagsChange = useCallback((projectId: string, userTags: UserTag[]) => {
    setReport((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        projects: prev.projects.map((p) =>
          p.projectId === projectId ? { ...p, userTags } : p
        ),
      };
    });
  }, []);

  const handleOpenHistory = useCallback(async (project: ReportProjectItem) => {
    setHistoryOpen(true);
    setHistoryProjectName(project.name);
    setHistory([]);
    setHistoryLoading(true);

    try {
      const data = await getProjectHistory(project.projectId);
      setHistory(data);
    } catch {
      setHistory([]);
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  if (!datesLoading && dates.length === 0) {
    return (
      <div style={{ textAlign: 'center', paddingTop: 120 }}>
        <Empty description="暂无 GitHub 每日开源榜单">
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => navigate('/import')}
          >
            导入日报
          </Button>
        </Empty>
      </div>
    );
  }

  return (
    <div className="report-page">
      <PageHeader
        reportDate={reportDate}
        totalCount={report?.projects.length ?? 0}
        filteredCount={filteredProjects.length}
      />

      <FilterBar
        reportDate={reportDate}
        dates={dates}
        selectedTags={selectedTags}
        selectedDirections={selectedDirections}
        keyword={keyword}
        allUserTags={allTags}
        selectedUserTags={selectedUserTags}
        favoriteStatus={favoriteStatus}
        onDateChange={handleDateChange}
        onTagsChange={setSelectedTags}
        onDirectionsChange={setSelectedDirections}
        onKeywordChange={setKeyword}
        onUserTagsChange={setSelectedUserTags}
        onFavoriteStatusChange={setFavoriteStatus}
        onReset={handleReset}
      />

      {(loading || datesLoading) ? (
        <div className="content" style={{ padding: '24px 32px' }}>
          <div className="project-list">
            {[1, 2, 3].map((i) => (
              <Card key={i} style={{ marginBottom: 16 }}>
                <Skeleton active paragraph={{ rows: 4 }} />
              </Card>
            ))}
          </div>
          <div className="summary-panel">
            <Skeleton active paragraph={{ rows: 6 }} />
          </div>
        </div>
      ) : report ? (
        <div className="content">
          <div className="project-list">
            <div className="project-list-header">
              项目列表
              {filteredProjects.length !== report.projects.length && (
                <span style={{ color: '#faad14', marginLeft: 8 }}>
                  · 筛选后 {filteredProjects.length} 个
                </span>
              )}
            </div>

            {filteredProjects.length === 0 ? (
              <div style={{ textAlign: 'center', padding: 60 }}>
                <Empty description="没有符合条件的项目">
                  <Button onClick={handleReset}>重置筛选</Button>
                </Empty>
              </div>
            ) : (
              filteredProjects.map((p) => (
                <ProjectCard
                  key={`${p.rank}-${p.repoFullName}`}
                  project={p}
                  allTags={allTags}
                  onFavoriteChange={handleFavoriteChange}
                  onTagsChange={handleTagsChange}
                  onOpenHistory={handleOpenHistory}
                />
              ))
            )}
          </div>

          <DailySummary
            researchProjects={report.summary.researchProjects}
            sourceCodeProjects={report.summary.sourceCodeProjects}
            aiTrend={report.summary.aiTrend}
          />
        </div>
      ) : null}

      <ProjectHistoryModal
        open={historyOpen}
        loading={historyLoading}
        projectName={historyProjectName}
        history={history}
        onClose={() => setHistoryOpen(false)}
      />
    </div>
  );
}
