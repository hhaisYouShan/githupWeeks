import {useSearchParams} from 'react-router-dom';
import {useQuery} from '@tanstack/react-query';
import {settingsService} from '../../services/settings';
import {Button,State} from '../../shared/WeeklyUI';
import GeneralSettingsPage from './GeneralSettingsPage';
import GithubSettingsPage from './GithubSettingsPage';
import ModelSettingsPage from './ModelSettingsPage';
function CollectionRules(){
 const q=useQuery({queryKey:['settings','collection'],queryFn:({signal})=>settingsService.collection(signal)});
 if(q.isPending)return <State kind="loading" title="加载采集规则"/>;
 if(q.isError)return <State kind="error" title={q.error.message} retry={()=>void q.refetch()}/>;
 return <section><h2>采集规则（只读）</h2><p>时区：{q.data.timezone}</p><p>计划：{q.data.scheduled_weekday} {q.data.scheduled_time}</p><p>截止：{q.data.deadline_weekday} {q.data.deadline_time}</p><p>重试间隔：{q.data.retry_minutes.join('、')} 分钟</p></section>;
}
const tabs=[['general','常规设置'],['github','GitHub 配置'],['models','AI 模型'],['collection','采集规则']] as const;
export default function SettingsPage(){
 const [params,setParams]=useSearchParams();const tab=params.get('tab')??'general';
 return <><h1>系统设置</h1><nav aria-label="设置分类">{tabs.map(([id,label])=><Button key={id} aria-pressed={tab===id} onClick={()=>setParams({tab:id})}>{label}</Button>)}</nav>{tab==='github'?<GithubSettingsPage/>:tab==='models'?<ModelSettingsPage/>:tab==='collection'?<CollectionRules/>:<GeneralSettingsPage/>}</>;
}
