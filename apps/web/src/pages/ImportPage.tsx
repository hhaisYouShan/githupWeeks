import { useEffect, useState } from 'react';
import {
  Typography,
  Input,
  DatePicker,
  Button,
  Card,
  Space,
  message,
  Alert,
  List,
  Modal,
  Tag,
} from 'antd';
import { useNavigate } from 'react-router-dom';
import { ArrowLeftOutlined, CheckCircleOutlined } from '@ant-design/icons';
import dayjs, { type Dayjs } from 'dayjs';
import {
  applyReportImportVersion,
  getReportImportVersions,
  importReport,
} from '../api';
import type { ReasonTag, ReportImportVersion } from '../types';

const { Title, Text } = Typography;
const { TextArea } = Input;

const EXAMPLE_JSON = JSON.stringify(
  {
    reportDate: '2026-06-27',
    title: 'GitHub 每日开源榜单',
    summary: {
      researchProjects: [
        { name: '项目A', repoFullName: 'owner/projectA', githubUrl: 'https://github.com/owner/projectA', reason: '推荐研究原因...' },
        { name: '项目B', repoFullName: 'owner/projectB', githubUrl: 'https://github.com/owner/projectB', reason: '推荐研究原因...' },
        { name: '项目C', repoFullName: 'owner/projectC', githubUrl: 'https://github.com/owner/projectC', reason: '推荐研究原因...' },
      ],
      sourceCodeProjects: [
        { name: '项目A', repoFullName: 'owner/projectA', githubUrl: 'https://github.com/owner/projectA', reason: '适合学习原因...' },
        { name: '项目B', repoFullName: 'owner/projectB', githubUrl: 'https://github.com/owner/projectB', reason: '适合学习原因...' },
        { name: '项目C', repoFullName: 'owner/projectC', githubUrl: 'https://github.com/owner/projectC', reason: '适合学习原因...' },
      ],
      aiTrend:
        '今天 AI 开源趋势主要集中在 Agent、Coding Agent、AI Infra 等方向。',
    },
    rawMarkdown: '这里保存 AI 原始输出的 Markdown 内容',
    projects: [
      {
        rank: 1,
        name: 'example-project',
        repoFullName: 'owner/example-project',
        githubUrl: 'https://github.com/owner/example-project',
        direction: 'AI Agent',
        reasonTags: ['今日爆火', 'AI 爆火'],
        stars: 12000,
        forks: 800,
        detailIntro:
          '这里是详情介绍，主要介绍该项目的核心功能、能力边界和适合使用场景，最少 50 字。',
        hotReason: '这里是爆火原因，分析项目为什么近期受到关注。',
        painPoint: '这里是问题痛点，分析项目解决了什么具体问题。',
      },
    ],
  },
  null,
  2
);

export default function ImportPage() {
  const navigate = useNavigate();
  const [reportDate, setReportDate] = useState<string>('');
  const [jsonContent, setJsonContent] = useState('');
  const [saving, setSaving] = useState(false);
  const [versionsLoading, setVersionsLoading] = useState(false);
  const [versions, setVersions] = useState<ReportImportVersion[]>([]);
  const [applyingImportId, setApplyingImportId] = useState<string | null>(null);

  const loadVersions = async (date: string) => {
    if (!date) {
      setVersions([]);
      return;
    }

    setVersionsLoading(true);
    try {
      const data = await getReportImportVersions(date);
      setVersions(data);
    } catch {
      setVersions([]);
    } finally {
      setVersionsLoading(false);
    }
  };

  useEffect(() => {
    void loadVersions(reportDate);
  }, [reportDate]);

  const handleApplyVersion = async (importId: string, navigateAfterApply = false) => {
    if (!reportDate) return;

    setApplyingImportId(importId);
    try {
      await applyReportImportVersion(reportDate, importId);
      message.success('已切换到选中的导入版本');
      await loadVersions(reportDate);
      if (navigateAfterApply) {
        navigate(`/?date=${reportDate}`);
      }
    } catch {
      message.error('切换版本失败，请重试');
    } finally {
      setApplyingImportId(null);
    }
  };

  const handleSave = async () => {
    if (!reportDate) {
      message.warning('请选择日期');
      return;
    }

    let parsed: unknown;
    try {
      parsed = JSON.parse(jsonContent.trim());
    } catch {
      message.error('JSON 格式不正确，请检查');
      return;
    }

    const data = parsed as Record<string, unknown>;

    if (!data.title || typeof data.title !== 'string') {
      message.error('缺少 title 字段');
      return;
    }
    if (!Array.isArray(data.projects)) {
      message.error('projects 必须是数组');
      return;
    }
    for (const p of data.projects as Array<Record<string, unknown>>) {
      if (!p.repoFullName || !p.name || !p.githubUrl) {
        message.error('每个项目必须包含 repoFullName、name、githubUrl');
        return;
      }
    }

    setSaving(true);
    try {
      const result = await importReport({
        reportDate,
        title: data.title as string,
        summary: {
          researchProjects: (data.summary as Record<string, unknown>)?.researchProjects as string[] || [],
          sourceCodeProjects: (data.summary as Record<string, unknown>)?.sourceCodeProjects as string[] || [],
          aiTrend: ((data.summary as Record<string, unknown>)?.aiTrend as string) || '',
        },
        rawMarkdown: (data.rawMarkdown as string) || '',
        projects: (data.projects as Array<Record<string, unknown>>).map((p, i) => ({
          rank: (p.rank as number) ?? i + 1,
          name: p.name as string,
          repoFullName: p.repoFullName as string,
          githubUrl: p.githubUrl as string,
          direction: (p.direction as string) || '其他',
          reasonTags: (p.reasonTags as ReasonTag[]) || [],
          stars: (p.stars as number) ?? null,
          forks: (p.forks as number) ?? null,
          detailIntro: (p.detailIntro as string) || '',
          hotReason: (p.hotReason as string) || '',
          painPoint: (p.painPoint as string) || '',
        })),
        forceReplace: false,
      });

      await loadVersions(reportDate);

      if (result.currentUpdated) {
        message.success(`保存成功！共导入 ${result.projectCount} 个项目`);
        navigate(`/?date=${reportDate}`);
        return;
      }

      message.success('该日期已有当前版本：本次导入已保存为新的历史版本');
      Modal.confirm({
        title: `发现 ${reportDate} 已存在当前版本`,
        content: '本次导入已经成功保存，并记录了导入时间。是否将这次导入设为当前展示版本？你之后仍可恢复到更早版本。',
        okText: '设为当前版本',
        cancelText: '先保留为历史版本',
        onOk: async () => {
          await handleApplyVersion(result.importId, true);
        },
      });
    } catch {
      message.error('保存失败，请重试');
    } finally {
      setSaving(false);
    }
  };

  const fillExample = () => {
    const today = new Date().toISOString().slice(0, 10);
    setReportDate(today);
    setJsonContent(EXAMPLE_JSON.replace('2026-06-27', today));
  };

  const handleDateChange = (date: Dayjs | null) => {
    if (date) {
      setReportDate(date.format('YYYY-MM-DD'));
    }
  };

  return (
    <div className="import-page-container">
      <div style={{ marginBottom: 24 }}>
        <Space align="center">
          <Button
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate('/')}
          >
            返回首页
          </Button>
          <Title level={3} style={{ margin: 0 }}>
            导入 GitHub 每日开源榜单
          </Title>
        </Space>
      </div>

      <Card style={{ maxWidth: 800 }}>
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          <Alert
            type="info"
            message="请粘贴符合格式的 JSON 数据，或点击「填充示例」查看格式要求"
            showIcon
          />

          <div>
            <Text strong>日报日期</Text>
            <br />
            <DatePicker
              value={reportDate ? dayjs(reportDate) : null}
              onChange={handleDateChange}
              placeholder="选择日报日期"
              style={{ width: '100%', marginTop: 4 }}
              inputReadOnly
            />
          </div>

          {reportDate ? (
            <Alert
              type={versions.length > 0 ? 'warning' : 'success'}
              showIcon
              message={
                versions.length > 0
                  ? `当前日期已存在 ${versions.length} 个导入版本。新的导入会先记录为历史版本，你可以选择是否设为当前版本。`
                  : '当前日期还没有日报记录，首次导入会直接成为当前版本。'
              }
            />
          ) : null}

          <div>
            <Space style={{ marginBottom: 4 }}>
              <Text strong>结构化 JSON 内容</Text>
              <Button size="small" onClick={fillExample}>
                填充示例
              </Button>
            </Space>
            <TextArea
              rows={24}
              value={jsonContent}
              onChange={(e) => setJsonContent(e.target.value)}
              placeholder="请粘贴 JSON 数据..."
              style={{ fontFamily: 'monospace', fontSize: 13 }}
            />
          </div>

          <Button
            type="primary"
            size="large"
            icon={<CheckCircleOutlined />}
            onClick={handleSave}
            loading={saving}
            disabled={!reportDate || !jsonContent.trim()}
            block
          >
            保存日报
          </Button>

          {reportDate ? (
            <Card
              size="small"
              title="导入历史与恢复"
              loading={versionsLoading}
            >
              {versions.length === 0 ? (
                <Text type="secondary">当前日期还没有可恢复的导入版本。</Text>
              ) : (
                <List
                  dataSource={versions}
                  renderItem={(item) => (
                    <List.Item
                      actions={[
                        item.isCurrent ? (
                          <Tag color="blue">当前版本</Tag>
                        ) : (
                          <Button
                            key="apply"
                            size="small"
                            onClick={() => void handleApplyVersion(item.id)}
                            loading={applyingImportId === item.id}
                          >
                            恢复到此版本
                          </Button>
                        ),
                      ]}
                    >
                      <List.Item.Meta
                        title={
                          <Space>
                            <Text strong>{item.title}</Text>
                            <Text type="secondary">{item.projectCount} 个项目</Text>
                          </Space>
                        }
                        description={`导入时间：${dayjs(item.importedAt).format('YYYY-MM-DD HH:mm:ss')}`}
                      />
                    </List.Item>
                  )}
                />
              )}
            </Card>
          ) : null}
        </Space>
      </Card>
    </div>
  );
}
