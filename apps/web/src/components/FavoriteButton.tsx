import { useState } from 'react';
import { Button, message } from 'antd';
import { StarOutlined, StarFilled } from '@ant-design/icons';
import { favoriteProject, unfavoriteProject } from '../api';

interface FavoriteButtonProps {
  projectId: string;
  isFavorite: boolean;
  onChange: (favorite: boolean) => void;
}

export default function FavoriteButton({ projectId, isFavorite, onChange }: FavoriteButtonProps) {
  const [loading, setLoading] = useState(false);

  const handleToggle = async () => {
    setLoading(true);
    try {
      if (isFavorite) {
        await unfavoriteProject(projectId);
        onChange(false);
        message.success('已取消收藏');
      } else {
        await favoriteProject(projectId);
        onChange(true);
        message.success('已收藏');
      }
    } catch {
      message.error('操作失败，请重试');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Button
      type="text"
      loading={loading}
      icon={isFavorite ? <StarFilled style={{ color: '#faad14' }} /> : <StarOutlined style={{ color: '#bfbfbf' }} />}
      onClick={handleToggle}
      style={{ padding: '2px 8px', fontSize: 13, height: 28 }}
    >
      {isFavorite ? '已收藏' : '收藏'}
    </Button>
  );
}
