import { useState, useEffect, useMemo, useCallback } from 'react';
import { Empty, Select, Input, Button, Space, Card, Typography, Tag as AntTag, Divider, Skeleton } from 'antd';
import { ReloadOutlined, StarFilled, GithubOutlined, StarOutlined, ForkOutlined } from '@ant-design/icons';
import { getFavorites, getTags } from '../api';
import type { FavoriteProjectItem, UserTag } from '../types';
import ProjectTagSelector from '../components/ProjectTagSelector';

const { Title, Text } = Typography;
const { Search } = Input;

const DIRECTIONS = [
  'AI Agent', 'LLM', 'RAG', 'MCP', 'Coding Agent',
  'AI Infra', 'AI App', 'AI 视频生产', 'AI Coding',
  '前端工程', 'DevTools', 'Infra', '数据处理', '自动化', '部署', '数据库', '其他',
];

const REASON_TAG_COLORS: Record<string, string> = {
  '今日爆火': 'red',
  '本周增长较快': 'orange',
  'AI 爆火': 'magenta',
  'AI 本周增长较快': 'purple',
};

function FavoriteProjectCard({
  item,
  allTags,
  onTagsChange,
}: {
  item: FavoriteProjectItem;
  allTags: UserTag[];
  onTagsChange: (projectId: string, tags: UserTag[]) => void;
}) {
  return (
    <Card className="project-card" hoverable>
      <div className="project-card-header">
        <div style={{ flex: 1, minWidth: 0 }}>
          <Space align="baseline" size={8}>
            <Title level={5} style={{ margin: 0 }}>
              {item.name}
            </Title>
          </Space>
          <div className="project-repo-name">
            <Text type="secondary" style={{ fontSize: 13 }}>
              {item.repoFullName}
            </Text>
          </div>
        </div>
        <Space size={8} align="center" style={{ flexShrink: 0 }}>
          <StarFilled style={{ color: '#faad14', fontSize: 16 }} />
          <Text style={{ fontSize: 13, color: '#faad14' }}>已收藏</Text>
          <a
            href={item.githubUrl}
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

      <div style={{ marginBottom: 12 }}>
        <Text type="secondary" style={{ fontSize: 12 }}>我的标签：</Text>
        <span style={{ display: 'inline', marginLeft: 4 }}>
          <ProjectTagSelector
            projectId={item.projectId}
            userTags={item.userTags}
            allTags={allTags}
            onChange={(tags) => onTagsChange(item.projectId, tags)}
          />
        </span>
      </div>

      {item.latestSnapshot && (
        <>
          <Divider style={{ margin: '12px 0' }} />

          <Space size={24} wrap style={{ marginBottom: 12 }}>
            <span>
              <Text type="secondary" style={{ fontSize: 13 }}>最近入榜：</Text>
              <Text strong style={{ fontSize: 13 }}>{item.latestSnapshot.reportDate}</Text>
            </span>
            <span>
              <Text type="secondary" style={{ fontSize: 13 }}>最近方向：</Text>
              <AntTag color="geekblue">{item.latestSnapshot.direction}</AntTag>
            </span>
            <span>
              <Text style={{ fontSize: 13 }}>
                <StarOutlined /> {item.latestSnapshot.stars != null ? item.latestSnapshot.stars.toLocaleString() : '-'}
              </Text>
            </span>
            <span>
              <Text style={{ fontSize: 13 }}>
                <ForkOutlined /> {item.latestSnapshot.forks != null ? item.latestSnapshot.forks.toLocaleString() : '-'}
              </Text>
            </span>
          </Space>

          <div style={{ marginBottom: 8 }}>
            {item.latestSnapshot.reasonTags.map((tag) => (
              <AntTag key={tag} color={REASON_TAG_COLORS[tag] || 'default'}>{tag}</AntTag>
            ))}
          </div>

          <div className="text-section">
            <div className="text-section-title">最近一次详情介绍</div>
            <Text>{item.latestSnapshot.detailIntro}</Text>
          </div>
        </>
      )}
    </Card>
  );
}

export default function FavoritesPage() {
  const [items, setItems] = useState<FavoriteProjectItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [allTags, setAllTags] = useState<UserTag[]>([]);

  const [selectedUserTags, setSelectedUserTags] = useState<string[]>([]);
  const [selectedDirections, setSelectedDirections] = useState<string[]>([]);
  const [keyword, setKeyword] = useState('');

  useEffect(() => {
    Promise.all([getFavorites(), getTags()])
      .then(([favItems, tags]) => {
        setItems(favItems);
        setAllTags(tags);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const handleRefresh = useCallback(async () => {
    setLoading(true);
    try {
      const favItems = await getFavorites();
      setItems(favItems);
    } catch {}
    setLoading(false);
  }, []);

  const filteredItems = useMemo(() => {
    let result = items;

    if (selectedUserTags.length > 0) {
      result = result.filter((p) =>
        p.userTags.some((t) => selectedUserTags.includes(t.id))
      );
    }

    if (selectedDirections.length > 0) {
      result = result.filter(
        (p) => p.latestSnapshot && selectedDirections.includes(p.latestSnapshot.direction)
      );
    }

    if (keyword.trim()) {
      const kw = keyword.toLowerCase();
      result = result.filter(
        (p) =>
          p.name.toLowerCase().includes(kw) ||
          p.repoFullName.toLowerCase().includes(kw) ||
          (p.latestSnapshot?.detailIntro || '').toLowerCase().includes(kw) ||
          (p.latestSnapshot?.hotReason || '').toLowerCase().includes(kw) ||
          (p.latestSnapshot?.painPoint || '').toLowerCase().includes(kw)
      );
    }

    return result;
  }, [items, selectedUserTags, selectedDirections, keyword]);

  const handleTagsChange = useCallback((projectId: string, userTags: UserTag[]) => {
    setItems((prev) =>
      prev.map((p) => (p.projectId === projectId ? { ...p, userTags } : p))
    );
    handleRefresh();
  }, [handleRefresh]);

  const handleReset = () => {
    setSelectedUserTags([]);
    setSelectedDirections([]);
    setKeyword('');
  };

  const hasFilters =
    selectedUserTags.length > 0 || selectedDirections.length > 0 || keyword.trim().length > 0;

  return (
    <div className="favorites-page">
      <div className="page-header">
        <div className="page-header-left">
          <Title level={3} style={{ marginBottom: 0 }}>收藏项目</Title>
          <Text type="secondary">{loading ? '加载中...' : `共收藏 ${items.length} 个项目`}</Text>
        </div>
      </div>

      <div className="filter-bar">
        <Space wrap size="small">
          <Select
            mode="multiple"
            placeholder="用户标签"
            value={selectedUserTags}
            onChange={setSelectedUserTags}
            options={allTags.map((t) => ({ label: t.name, value: t.id }))}
            style={{ minWidth: 160 }}
            allowClear
            maxTagCount={1}
          />
          <Select
            mode="multiple"
            placeholder="方向筛选"
            value={selectedDirections}
            onChange={setSelectedDirections}
            options={DIRECTIONS.map((d) => ({ label: d, value: d }))}
            style={{ minWidth: 180 }}
            allowClear
            maxTagCount={1}
          />
          <Search
            placeholder="搜索项目名称 / 详情..."
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            style={{ width: 260 }}
            allowClear
          />
          {hasFilters && (
            <Button icon={<ReloadOutlined />} onClick={handleReset}>
              重置
            </Button>
          )}
        </Space>
      </div>

      <div className="favorites-content">
        {loading ? (
          <div style={{ padding: 24 }}>
            {[1, 2, 3].map((i) => (
              <Card key={i} style={{ marginBottom: 16 }}>
                <Skeleton active paragraph={{ rows: 4 }} />
              </Card>
            ))}
          </div>
        ) : items.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 80 }}>
            <Empty description="暂无收藏项目，去每日榜单中收藏感兴趣的项目吧" />
          </div>
        ) : filteredItems.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 80 }}>
            <Empty description="没有符合条件的项目">
              <Button onClick={handleReset}>重置筛选</Button>
            </Empty>
          </div>
        ) : (
          <div style={{ padding: '0 32px', maxWidth: 900 }}>
            {filteredItems.map((item) => (
              <FavoriteProjectCard
                key={item.projectId}
                item={item}
                allTags={allTags}
                onTagsChange={handleTagsChange}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
