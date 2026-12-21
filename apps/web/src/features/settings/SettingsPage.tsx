import {useSearchParams} from 'react-router-dom';
import {useQuery} from '@tanstack/react-query';
import {settingsService} from '../../services/settings';
import {Button,State} from '../../shared/WeeklyUI';
import {beijingTime} from '../weekly/board';
import DatabaseSettingsPage from './DatabaseSettingsPage';
import GeneralSettingsPage from './GeneralSettingsPage';
import GithubSettingsPage from './GithubSettingsPage';
import ModelSettingsPage from './ModelSettingsPage';
import styles from './Settings.module.css';

const weekdays = {Monday:'周一', Saturday:'周六', Sunday:'周日'};

function CollectionRules(){
  const query=useQuery({
    queryKey:['settings','collection'],
    queryFn:({signal})=>settingsService.collection(signal),
    refetchInterval:60000,
  });
  if(query.isPending)return <State kind="loading" title="加载采集规则"/>;
  if(query.isError)return <State kind="error" title={query.error.message} retry={()=>void query.refetch()}/>;
  const rule=query.data;
  const temporary=rule.effective_deadline_weekday!==rule.deadline_weekday;
  return <section className={styles.panel}>
    <h2>采集规则（只读）</h2>
    <dl className={styles.rules}>
      <dt>采集范围</dt><dd>GitHub Trending 周榜 · 全部语言</dd>
      <dt>时区</dt><dd>北京时间（{rule.timezone}）</dd>
      <dt>自动采集</dt><dd>每{weekdays[rule.scheduled_weekday]} {rule.scheduled_time}</dd>
      <dt>失败重试</dt><dd>最多 {rule.retry_minutes.length} 次，依次等待 {rule.retry_minutes.join('、')} 分钟</dd>
      <dt>延迟采集截止</dt>
      <dd>
        {weekdays[rule.effective_deadline_weekday]} {rule.deadline_time} 前
        {temporary&&<span>（临时验收，正式截止为{weekdays[rule.deadline_weekday]} {rule.deadline_time}）</span>}
      </dd>
      <dt>下次采集</dt><dd>{rule.next_scheduled_at===null?'暂未提供':beijingTime(rule.next_scheduled_at)}</dd>
    </dl>
  </section>;
}

const tabs=[['general','常规设置'],['github','GitHub 配置'],['models','AI 模型'],['collection','采集规则'],['database','数据管理']] as const;
export default function SettingsPage(){
  const [params,setParams]=useSearchParams();
  const requestedTab=params.get('tab');
  const tab=tabs.find(([id])=>id===requestedTab)?.[0]??'general';
  return <>
    <h1>系统设置</h1>
    <nav className="gw-tabs" aria-label="设置分类">
      {tabs.map(([id,label])=><Button key={id} aria-pressed={tab===id} onClick={()=>setParams({tab:id})}>{label}</Button>)}
    </nav>
    <div className={'preferences '+tab}>{tab==='github'?<GithubSettingsPage/>:tab==='models'?<ModelSettingsPage/>:tab==='database'?<DatabaseSettingsPage/>:tab==='collection'?<CollectionRules/>:<GeneralSettingsPage/>}</div>
  </>;
}
