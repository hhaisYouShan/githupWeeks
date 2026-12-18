import { DatePicker, Select, Input, Button, Space } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import type { Dayjs } from 'dayjs';
import dayjs from 'dayjs';
import type { UserTag } from '../types';

const { Search } = Input;

const REASON_TAGS = ['今日爆火', '本周增长较快', 'AI 爆火', 'AI 本周增长较快'];

const DIRECTIONS = [
  'AI Agent', 'LLM', 'RAG', 'MCP', 'Coding Agent',
  'AI Infra', 'AI App', 'AI 视频生产', 'AI Coding',
  '前端工程', 'DevTools', 'Infra', '数据处理', '自动化', '部署', '数据库', '其他',
];

const FAVORITE_STATUS_OPTIONS = [
  { label: '全部', value: 'all' },
  { label: '已收藏', value: 'favorite' },
  { label: '未收藏', value: 'unfavorite' },
];

interface FilterBarProps {
  reportDate: string;
  dates: string[];
  selectedTags: string[];
  selectedDirections: string[];
  keyword: string;
  allUserTags: UserTag[];
  selectedUserTags: string[];
  favoriteStatus: 'all' | 'favorite' | 'unfavorite';
  onDateChange: (date: string) => void;
  onTagsChange: (tags: string[]) => void;
  onDirectionsChange: (directions: string[]) => void;
  onKeywordChange: (keyword: string) => void;
  onUserTagsChange: (tagIds: string[]) => void;
  onFavoriteStatusChange: (status: 'all' | 'favorite' | 'unfavorite') => void;
  onReset: () => void;
}

export default function FilterBar({
  reportDate,
  dates,
  selectedTags,
  selectedDirections,
  keyword,
  allUserTags,
  selectedUserTags,
  favoriteStatus,
  onDateChange,
  onTagsChange,
  onDirectionsChange,
  onKeywordChange,
  onUserTagsChange,
  onFavoriteStatusChange,
  onReset,
}: FilterBarProps) {
  const handleDateChange = (date: Dayjs | null) => {
    if (date) onDateChange(date.format('YYYY-MM-DD'));
  };

  const disabledDate = (current: Dayjs) => {
    if (!dates.length) return false;
    return !dates.includes(current.format('YYYY-MM-DD'));
  };

  const hasFilters =
    selectedTags.length > 0 ||
    selectedDirections.length > 0 ||
    keyword.trim().length > 0 ||
    selectedUserTags.length > 0 ||
    favoriteStatus !== 'all';

  return (
    <div className="filter-bar">
      <Space wrap size="small" style={{ width: '100%', justifyContent: 'flex-start' }}>
        <DatePicker
          value={reportDate ? dayjs(reportDate) : null}
          onChange={handleDateChange}
          disabledDate={disabledDate}
          placeholder="选择日期"
          style={{ width: 140 }}
        />
        <Select
          mode="multiple"
          placeholder="入选原因标签"
          value={selectedTags}
          onChange={onTagsChange}
          options={REASON_TAGS.map((t) => ({ label: t, value: t }))}
          style={{ minWidth: 160 }}
          allowClear
          maxTagCount={1}
        />
        <Select
          mode="multiple"
          placeholder="用户标签"
          value={selectedUserTags}
          onChange={onUserTagsChange}
          options={allUserTags.map((t) => ({ label: t.name, value: t.id }))}
          style={{ minWidth: 160 }}
          allowClear
          maxTagCount={1}
        />
        <Select
          mode="multiple"
          placeholder="方向筛选"
          value={selectedDirections}
          onChange={onDirectionsChange}
          options={DIRECTIONS.map((d) => ({ label: d, value: d }))}
          style={{ minWidth: 180 }}
          allowClear
          maxTagCount={1}
        />
        <Select
          value={favoriteStatus}
          onChange={onFavoriteStatusChange}
          options={FAVORITE_STATUS_OPTIONS}
          style={{ width: 100 }}
        />
        <Search
          placeholder="搜索项目名称 / 详情 / 痛点..."
          value={keyword}
          onChange={(e) => onKeywordChange(e.target.value)}
          style={{ width: 260 }}
          allowClear
        />
        {hasFilters && (
          <Button icon={<ReloadOutlined />} onClick={onReset}>
            重置
          </Button>
        )}
      </Space>
    </div>
  );
}
