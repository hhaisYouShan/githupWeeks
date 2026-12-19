import { useQuery } from '@tanstack/react-query';
import { request } from '../../services/http';

type Item = {
  rank: number;
  full_name: string;
  url: string;
  description: string | null;
  language: string | null;
  stars_total: number | null;
  forks_total: number | null;
  stars_period: number | null;
};
type Preview = { fetched_at: number; source_url: string; items: Item[] };

export function LivePreview() {
  const result = useQuery({
    queryKey: ['live-trending-preview'],
    queryFn: ({ signal }) => request<Preview>('/collection/live-preview', { signal }),
    staleTime: 60000,
    retry: false,
  });
  if (result.isPending) return <p>正在读取 GitHub 实时周榜…</p>;
  if (result.isError || !result.data) return <section><p>实时周榜暂时不可用</p><button type="button" onClick={() => void result.refetch()}>重试</button></section>;
  const data = result.data;
  return <section aria-label="GitHub 实时周榜预览">
    <h2>GitHub 实时周榜预览</h2>
    <p>抓取时间：{new Date(data.fetched_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}（北京时间） · <a href={data.source_url} target="_blank" rel="noopener noreferrer">官方来源</a></p>
    <p>仅供核对，不是本期正式快照，也不会写入历史记录。</p>
    <p>上方筛选及数量仅针对正式榜单。</p>
    {data.items.map(item => <article key={item.full_name}>
      <h3>#{item.rank} <a href={item.url} target="_blank" rel="noopener noreferrer">{item.full_name}</a></h3>
      <p>{item.description || '暂无介绍'}</p>
      <p>{item.language || '未知语言'} · Stars {item.stars_total?.toLocaleString() ?? '—'} · 本周新增 {item.stars_period?.toLocaleString() ?? '—'} · Forks {item.forks_total?.toLocaleString() ?? '—'}</p>
    </article>)}
  </section>;
}
