import { Typography, Divider } from 'antd';
import {
  ExperimentOutlined,
  CodeOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import type { SummaryProject } from '../types';

const { Title, Text } = Typography;

interface DailySummaryProps {
  researchProjects: SummaryProject[];
  sourceCodeProjects: SummaryProject[];
  aiTrend: string;
}

export default function DailySummary({
  researchProjects,
  sourceCodeProjects,
  aiTrend,
}: DailySummaryProps) {
  if (!researchProjects.length && !sourceCodeProjects.length && !aiTrend) {
    return null;
  }

  return (
    <div className="summary-panel">
      <div style={{ padding: '20px' }}>
        <Title level={5} style={{ marginBottom: 16 }}>
          每日总结
        </Title>

        <div className="summary-section">
          <Title level={5} style={{ fontSize: 14, marginBottom: 8 }}>
            <ExperimentOutlined /> 最值得研究
          </Title>
          {researchProjects.map((item, i) => (
            <div key={i} className="summary-item">
              <a href={item.githubUrl} target="_blank" rel="noopener noreferrer">
                <Text strong style={{ fontSize: 13 }}>
                  {i + 1}. {item.name}
                </Text>
              </a>
              <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 2, lineHeight: 1.5 }}>
                {item.reason}
              </Text>
            </div>
          ))}
        </div>

        <Divider style={{ margin: '12px 0' }} />

        <div className="summary-section">
          <Title level={5} style={{ fontSize: 14, marginBottom: 8 }}>
            <CodeOutlined /> 适合学习源码
          </Title>
          {sourceCodeProjects.map((item, i) => (
            <div key={i} className="summary-item">
              <a href={item.githubUrl} target="_blank" rel="noopener noreferrer">
                <Text strong style={{ fontSize: 13 }}>
                  {i + 1}. {item.name}
                </Text>
              </a>
              <Text type="secondary" style={{ fontSize: 12, display: 'block', marginTop: 2, lineHeight: 1.5 }}>
                {item.reason}
              </Text>
            </div>
          ))}
        </div>

        {aiTrend && (
          <>
            <Divider style={{ margin: '12px 0' }} />
            <div className="summary-section">
              <Title level={5} style={{ fontSize: 14, marginBottom: 8 }}>
                <ThunderboltOutlined /> AI 开源趋势
              </Title>
              <Text type="secondary" style={{ fontSize: 13, lineHeight: 1.7 }}>
                {aiTrend}
              </Text>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
