import {useState} from 'react';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {Link,useSearchParams} from 'react-router-dom';
import {collectionService} from '../../services/collection';
import type {TaskStatus,TaskType} from '../../services/contracts';
import {Button,State,Confirm,Pagination} from '../../shared/WeeklyUI';

const statuses:TaskStatus[]=['queued','running','succeeded','failed','cancelled','interrupted'];
const types:TaskType[]=['collection','metadata_refresh','readme_refresh','introduction_generate','chat_generate','backup','restore'];
export default function CollectionPage(){
 const client=useQueryClient();const [params,setParams]=useSearchParams();
 const page=Math.max(1,Math.floor(Number(params.get('page')))||1);
 const status=statuses.find(s=>s===params.get('status'));const type=types.find(t=>t===params.get('type'));
 const [confirm,setConfirm]=useState(false);
 const overview=useQuery({queryKey:['collection','overview'],queryFn:({signal})=>collectionService.overview(signal),refetchInterval:5000});
 const tasks=useQuery({queryKey:['collection','tasks',page,type,status],queryFn:({signal})=>collectionService.tasks(page,type,status,signal),refetchInterval:5000});
 const action=useMutation({mutationFn:async (kind:'run'|'metadata'|'introductions')=>kind==='run'?collectionService.run(crypto.randomUUID(),overview.data?.active_collection?.id):collectionService.retryBatch(kind,crypto.randomUUID()),onSuccess:()=>{setConfirm(false);void client.invalidateQueries({queryKey:['collection']});}});
 const data=overview.data;
 return <><h1>采集管理</h1>{overview.isPending?<State kind="loading" title="加载采集状态"/>:overview.isError?<State kind="error" title={overview.error.message} retry={()=>void overview.refetch()}/>:data&&<section><p>当前周期：{data.current_period?.period_start_date??'—'} · {data.current_period?.status??'—'}</p><p>剩余重试次数：{data.retry_remaining}</p><p>当前任务：{data.active_collection?.status??'无'}</p><Button disabled={!data.manual_collection.allowed||action.isPending} onClick={()=>data.manual_collection.confirmation_required||data.active_collection?setConfirm(true):action.mutate('run')}>手动采集</Button><p>{data.manual_collection.message}</p>
 <p>项目资料 · 等待 {data.metadata.queued} · 运行中 {data.metadata.running} · 成功 {data.metadata.succeeded} · 部分成功 {data.metadata.partial} · 失败 {data.metadata.failed}</p>
 <Button disabled={!(data.metadata.failed || data.metadata.partial) || action.isPending} onClick={()=>action.mutate('metadata')}>重试失败资料</Button>
 <p>中文介绍 · 等待 {data.introductions.queued} · 生成中 {data.introductions.running} · 成功 {data.introductions.succeeded} · 失败 {data.introductions.failed}</p>
 <Button disabled={!data.introductions.failed||action.isPending} onClick={()=>action.mutate('introductions')}>重试失败介绍</Button></section>}
 {action.isError&&<State kind="error" title={action.error.message}/>}
 {action.isSuccess&&<p role="status">任务已受理，请查看任务状态。</p>}
 {confirm&&<Confirm title="确认手动采集" busy={action.isPending} onCancel={()=>setConfirm(false)} onConfirm={()=>action.mutate('run')}>确认启动采集；如有在途任务，将请求服务端安全替换。</Confirm>}
 <h2>任务列表</h2><label>类型 <select value={type??''} onChange={e=>setParams({type:e.target.value,status:status??''})}><option value="">全部</option>{types.map(t=><option key={t}>{t}</option>)}</select></label><label>状态 <select value={status??''} onChange={e=>setParams({type:type??'',status:e.target.value})}><option value="">全部</option>{statuses.map(s=><option key={s}>{s}</option>)}</select></label>
 {tasks.isPending?<State kind="loading" title="加载任务"/>:tasks.isError?<State kind="error" title={tasks.error.message} retry={()=>void tasks.refetch()}/>:<>{!tasks.data.items.length?<State kind="empty" title="暂无任务"/>:<table><thead><tr><th>任务</th><th>状态</th><th>触发方式</th></tr></thead><tbody>{tasks.data.items.map(t=><tr key={t.id}><td><Link to={'/collection/'+t.id}>{t.task_type}</Link></td><td>{t.status}</td><td>{t.trigger_type}</td></tr>)}</tbody></table>}<Pagination page={tasks.data.page} total={tasks.data.total} size={tasks.data.page_size} onChange={p=>setParams(old=>{const next=new URLSearchParams(old);next.set('page',String(p));return next;})}/></>}</>;
}
