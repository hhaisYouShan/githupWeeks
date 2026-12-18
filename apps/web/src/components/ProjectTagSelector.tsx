import { useState } from 'react';
import { Tag, Select, message, Space, Button } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { addProjectTag, removeProjectTag } from '../api';
import type { UserTag } from '../types';

interface ProjectTagSelectorProps {
  projectId: string;
  userTags: UserTag[];
  allTags: UserTag[];
  onChange: (tags: UserTag[]) => void;
}

export default function ProjectTagSelector({
  projectId,
  userTags,
  allTags,
  onChange,
}: ProjectTagSelectorProps) {
  const [adding, setAdding] = useState(false);

  const availableTags = allTags.filter(
    (t) => !userTags.some((ut) => ut.id === t.id)
  );

  const handleAdd = async (tagId: string) => {
    try {
      const result = await addProjectTag(projectId, tagId);
      onChange(result.tags);
    } catch {
      message.error('添加标签失败');
    }
  };

  const handleRemove = async (tagId: string) => {
    try {
      const result = await removeProjectTag(projectId, tagId);
      onChange(result.tags);
    } catch {
      message.error('移除标签失败');
    }
  };

  return (
    <Space size={4} wrap>
      {userTags.map((tag) => (
        <Tag
          key={tag.id}
          color={tag.color || 'default'}
          closable
          onClose={() => handleRemove(tag.id)}
          style={{ marginRight: 0, cursor: 'default' }}
        >
          {tag.name}
        </Tag>
      ))}
      {adding ? (
        <Select
          size="small"
          placeholder="选择标签"
          style={{ width: 120 }}
          autoFocus
          options={availableTags.map((t) => ({ label: t.name, value: t.id }))}
          onSelect={(value) => {
            setAdding(false);
            handleAdd(value);
          }}
          onBlur={() => setAdding(false)}
          popupMatchSelectWidth={false}
        />
      ) : availableTags.length > 0 ? (
        <Button
          size="small"
          type="dashed"
          icon={<PlusOutlined />}
          onClick={() => setAdding(true)}
          style={{ fontSize: 12, height: 22, padding: '0 6px' }}
        >
          添加标签
        </Button>
      ) : null}
    </Space>
  );
}
