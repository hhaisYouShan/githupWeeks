import { Typography, Space } from 'antd';
import { CalendarOutlined, AppstoreOutlined } from '@ant-design/icons';

const { Title, Text } = Typography;

interface PageHeaderProps {
  reportDate: string;
  totalCount: number;
  filteredCount: number;
}

export default function PageHeader({ reportDate, totalCount, filteredCount }: PageHeaderProps) {
  return (
    <div className="page-header">
      <div className="page-header-left">
        <Title level={3} style={{ margin: 0 }}>
          GitHub 每日开源榜单
        </Title>
        <Text type="secondary" style={{ fontSize: 14 }}>
          查看每天 AI 整理的 GitHub 热门开源项目、AI 项目和增长较快项目
        </Text>
      </div>
      <div className="page-header-right">
        <Space size="large">
          <Space size={4}>
            <CalendarOutlined style={{ color: '#8c8c8c' }} />
            <Text>当前日期</Text>
            <Text strong>{reportDate}</Text>
          </Space>
          <Space size={4}>
            <AppstoreOutlined style={{ color: '#8c8c8c' }} />
            <Text>
              共 <strong>{totalCount}</strong> 个项目
              {filteredCount !== totalCount && (
                <span style={{ color: '#8c8c8c' }}> · 筛选后 <strong>{filteredCount}</strong> 个</span>
              )}
            </Text>
          </Space>
        </Space>
      </div>
    </div>
  );
}
