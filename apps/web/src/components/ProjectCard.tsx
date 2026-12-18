import { Card, Tag, Typography, Space, Divider } from 'antd';
import {
  StarOutlined,
  ForkOutlined,
  GithubOutlined,
  CompassOutlined,
  TrophyOutlined,
} from '@ant-design/icons';
import type { ReportProjectItem, UserTag } from '../types';
import FavoriteButton from './FavoriteButton';
import ProjectTagSelector from './ProjectTagSelector';

const { Title, Text } = Typography;

interface ProjectCardProps {
  project: ReportProjectItem;
  allTags: UserTag[];
  onFavoriteChange: (projectId: string, isFavorite: boolean) => void;
  onTagsChange: (projectId: string, userTags: UserTag[]) => void;
  onOpenHistory: (project: ReportProjectItem) => void;
}

const REASON_TAG_COLORS: Record<string, string> = {
  '今日爆火': 'red',
  '本周增长较快': 'orange',
  'AI 爆火': 'magenta',
  'AI 本周增长较快': 'purple',
};

function formatGithubCount(value: number | null) {
  if (value == null) return '-';
  if (value < 1000) return value.toLocaleString();

  const units = [
    { threshold: 1_000_000_000, suffix: 'b' },
    { threshold: 1_000_000, suffix: 'm' },
    { threshold: 1_000, suffix: 'k' },
  ];

  const unit = units.find((item) => value >= item.threshold);
  if (!unit) return value.toLocaleString();

  const scaled = value / unit.threshold;
  const digits = scaled >= 100 ? 0 : scaled >= 10 ? 1 : 1;
  const formatted = scaled.toFixed(digits).replace(/\.0$/, '');
  return `${formatted}${unit.suffix}`;
}

export default function ProjectCard({
  project,
  allTags,
  onFavoriteChange,
  onTagsChange,
  onOpenHistory,
}: ProjectCardProps) {
  return (
    <Card className="project-card" hoverable>
      <div className="project-card-header">
        <div style={{ flex: 1, minWidth: 0 }}>
          <Space align="baseline" size={8}>
            <Tag color="blue" style={{ margin: 0, fontSize: 13 }}>#{project.rank}</Tag>
            <Title level={5} style={{ margin: 0 }}>
              {project.name}
            </Title>
          </Space>
          <div className="project-repo-name">
            <Text type="secondary" style={{ fontSize: 13 }}>
              {project.repoFullName}
            </Text>
          </div>
        </div>
        <Space size={8} align="center" style={{ flexShrink: 0 }}>
          <FavoriteButton
            projectId={project.projectId}
            isFavorite={project.isFavorite}
            onChange={(fav) => onFavoriteChange(project.projectId, fav)}
          />
          <a
            href={project.githubUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="project-github-link"
          >
            <Space size={4}>
              <GithubOutlined />
              <Text style={{ fontSize: 13 }}>GitHub</Text>
            </Space>
          </a>
        </Space>
      </div>

      <div className="project-meta">
        <Space size={4} wrap>
          <Tag icon={<CompassOutlined />} color="geekblue">{project.direction}</Tag>
          {project.reasonTags.map((tag) => (
            <Tag key={tag} color={REASON_TAG_COLORS[tag] || 'default'} icon={<TrophyOutlined />}>
              {tag}
            </Tag>
          ))}
        </Space>
        <Space size={16}>
          <Text
            style={{ fontSize: 14, cursor: 'pointer' }}
            onClick={() => onOpenHistory(project)}
          >
            <StarOutlined /> {formatGithubCount(project.stars)}
          </Text>
          <Text
            style={{ fontSize: 14, cursor: 'pointer' }}
            onClick={() => onOpenHistory(project)}
          >
            <ForkOutlined /> {formatGithubCount(project.forks)}
          </Text>
        </Space>
      </div>

      <div style={{ marginBottom: 12 }}>
        <Text type="secondary" style={{ fontSize: 12 }}>入选原因：</Text>
        <span style={{ display: 'inline', marginLeft: 4 }}>
          {project.reasonTags.map((tag) => (
            <Tag key={tag} color={REASON_TAG_COLORS[tag] || 'default'}>{tag}</Tag>
          ))}
        </span>
      </div>

      <div style={{ marginBottom: 12 }}>
        <Text type="secondary" style={{ fontSize: 12 }}>我的标签：</Text>
        <span style={{ display: 'inline', marginLeft: 4 }}>
          <ProjectTagSelector
            projectId={project.projectId}
            userTags={project.userTags}
            allTags={allTags}
            onChange={(tags) => onTagsChange(project.projectId, tags)}
          />
        </span>
      </div>

      <Divider style={{ margin: '12px 0' }} />

      <div className="text-section">
        <div className="text-section-title">详情介绍</div>
        <Text>{project.detailIntro}</Text>
      </div>

      <div className="text-section">
        <div className="text-section-title">爆火原因</div>
        <Text>{project.hotReason}</Text>
      </div>

      <div className="text-section">
        <div className="text-section-title">问题痛点</div>
        <Text>{project.painPoint}</Text>
      </div>
    </Card>
  );
}
