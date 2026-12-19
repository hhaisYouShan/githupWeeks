import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {useParams,useSearchParams} from 'react-router-dom';
import AssistantPanel from '../assistant/AssistantPanel';
import Markdown from 'react-markdown';
import {weeklyService} from '../../services/weekly';
import {Button,State} from '../../shared/WeeklyUI';

function ProjectHistory({id}:{id:string}){
  const history=useQuery({queryKey:['history',id],queryFn:({signal})=>weeklyService.history(id,signal)});
  if(history.isPending)return <State kind="loading" title="加载上榜历史"/>;
  if(history.isError)return <State kind="error" title={history.error.message} retry={()=>void history.refetch()}/>;
  return <section><h2>上榜历史</h2>{history.data.points.length===0?<State kind="empty" title="暂无历史"/>:<table><thead><tr><th>周期</th><th>排名</th><th>新增 Stars</th></tr></thead><tbody>{history.data.points.map(point=><tr key={point.period.id}><td>{point.period.period_start_date}</td><td>{point.metrics?.rank??'—'}</td><td>{point.metrics?.stars_period??'—'}</td></tr>)}</tbody></table>}</section>;
}
function ProjectReadme({id}:{id:string}){
  const readme=useQuery({queryKey:['readme',id],queryFn:({signal})=>weeklyService.readme(id,signal)});
  if(readme.isPending)return <State kind="loading" title="加载 README"/>;
  if(readme.isError)return <State kind="error" title={readme.error.message} retry={()=>void readme.refetch()}/>;
  return <section><h2>README</h2><p>资料状态：{readme.data.fetch_status}</p>{readme.data.markdown?<Markdown skipHtml components={{a:({href,children})=><a href={href} target="_blank" rel="noopener noreferrer">{children}</a>}}>{readme.data.markdown}</Markdown>:<State kind="empty" title="暂无 README"/>}</section>;
}
export default function ProjectPage(){
  const {owner='',repo=''}=useParams();const [params]=useSearchParams();const period=params.get('period_date')??undefined;const client=useQueryClient();
  const detail=useQuery({queryKey:['project',owner,repo,period],queryFn:({signal})=>weeklyService.resolve(owner,repo,signal,period)});
  const favorite=useMutation({mutationFn:({id,enabled}:{id:string;enabled:boolean})=>weeklyService.favorite(id,enabled),onSettled:()=>Promise.all([client.invalidateQueries({queryKey:['project']}),client.invalidateQueries({queryKey:['repositories']})])});
  if(detail.isPending)return <State kind="loading" title="加载项目详情"/>;
  if(detail.isError)return <State kind="error" title={detail.error.message} retry={()=>void detail.refetch()}/>;
  const {repository:r,chat_gate}=detail.data;
  return <><h1>{r.full_name}</h1><p>{r.description}</p><p>{r.language??'未知语言'} · Stars {r.metrics.stars_total??'—'} · Forks {r.metrics.forks_total??'—'}</p><Button disabled={favorite.isPending} onClick={()=>favorite.mutate({id:r.id,enabled:!r.favorite})}>{r.favorite?'取消收藏':'收藏'}</Button>{favorite.isError&&<State kind="error" title={favorite.error.message}/>}<section><h2>项目介绍</h2><p>{r.introduction.content??'暂无介绍'}</p></section><ProjectHistory id={r.id}/><ProjectReadme id={r.id}/><AssistantPanel key={r.id} repositoryId={r.id} allowed={chat_gate.allowed}/>{!chat_gate.allowed&&<p>{chat_gate.message??'暂不可使用 AI 助手'}</p>}</>;
}
