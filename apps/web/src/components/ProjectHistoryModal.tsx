import { Empty, Modal, Spin } from 'antd';
import { useEffect, useRef, useState } from 'react';
import type { ProjectHistoryPoint } from '../types';

interface ProjectHistoryModalProps {
  open: boolean;
  loading: boolean;
  projectName: string;
  history: ProjectHistoryPoint[];
  onClose: () => void;
}

export default function ProjectHistoryModal({
  open,
  loading,
  projectName,
  history,
  onClose,
}: ProjectHistoryModalProps) {
  const chartRef = useRef<HTMLDivElement | null>(null);
  const [chartLoading, setChartLoading] = useState(false);

  useEffect(() => {
    if (!open || !chartRef.current || history.length === 0) return;

    let disposed = false;
    let chart: { resize: () => void; dispose: () => void; setOption: (option: unknown) => void } | null = null;

    setChartLoading(true);

    const renderChart = async () => {
      const echarts = await import('echarts');
      if (disposed || !chartRef.current) return;

      const dates = history.map((item) => item.reportDate);
      const stars = history.map((item) => item.stars);
      const forks = history.map((item) => item.forks);

      chart = echarts.init(chartRef.current);
      chart.setOption({
        animation: true,
        color: ['#1677ff', '#52c41a'],
        grid: {
          top: 32,
          right: 24,
          bottom: 32,
          left: 56,
        },
        tooltip: {
          trigger: 'axis',
          backgroundColor: 'rgba(255, 255, 255, 0.96)',
          borderColor: '#e5e7eb',
          borderWidth: 1,
          textStyle: {
            color: '#1f2937',
          },
          formatter: (params: any) => {
            const lines = [`<div style="margin-bottom:6px;">${params[0]?.axisValue ?? ''}</div>`];
            params.forEach((item: any) => {
              lines.push(
                `<div style="display:flex;align-items:center;justify-content:space-between;gap:16px;">` +
                  `<span>${item.marker}${item.seriesName}</span>` +
                  `<strong>${item.value == null ? '-' : Number(item.value).toLocaleString()}</strong>` +
                `</div>`
              );
            });
            return lines.join('');
          },
        },
        legend: {
          top: 0,
          right: 24,
          data: ['Stars', 'Forks'],
        },
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: dates,
          axisLine: {
            lineStyle: {
              color: '#d9d9d9',
            },
          },
        },
        yAxis: {
          type: 'value',
          splitLine: {
            lineStyle: {
              color: '#f0f0f0',
            },
          },
        },
        series: [
          {
            name: 'Stars',
            type: 'line',
            smooth: true,
            symbol: 'circle',
            symbolSize: 8,
            data: stars,
            connectNulls: true,
          },
          {
            name: 'Forks',
            type: 'line',
            smooth: true,
            symbol: 'circle',
            symbolSize: 8,
            data: forks,
            connectNulls: true,
          },
        ],
      });

      setChartLoading(false);
    };

    void renderChart();

    const handleResize = () => chart?.resize();
    window.addEventListener('resize', handleResize);

    return () => {
      disposed = true;
      setChartLoading(false);
      window.removeEventListener('resize', handleResize);
      chart?.dispose();
    };
  }, [open, history]);

  return (
    <Modal
      open={open}
      title={`${projectName} 历史记录`}
      onCancel={onClose}
      footer={null}
      width={860}
      getContainer={false}
      destroyOnHidden
    >
      {loading ? (
        <div style={{ minHeight: 320, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Spin tip="加载历史数据中..." />
        </div>
      ) : history.length === 0 ? (
        <Empty description="暂无历史记录" style={{ padding: '48px 0' }} />
      ) : (
        <div style={{ position: 'relative', minHeight: 360 }}>
          <div ref={chartRef} style={{ width: '100%', height: 360 }} />
          {chartLoading ? (
            <div
              style={{
                position: 'absolute',
                inset: 0,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                background: 'rgba(255, 255, 255, 0.72)',
              }}
            >
              <Spin tip="渲染图表中..." />
            </div>
          ) : null}
        </div>
      )}
    </Modal>
  );
}
