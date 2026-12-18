import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {Link,useParams,useSearchParams} from 'react-router-dom';
import {Button,State,SearchBox,Pagination} from '../../shared/WeeklyUI';
import {weeklyService} from '../../services/weekly';
export default function RepositoryList({mode}:{mode:'weekly'|'search'|'favorites'}){
 const {date}=useParams();const [params,setParams]=useSearchParams();const q=(params.get('q')??'').trim();const page=Math.max(1,Number(params.get('page'))||1);const client=useQueryClient();
 const result=useQuery({queryKey:['repositories',mode,date,q,page],enabled:mode!=='search'||q.length>0,queryFn:async({signal})=>{
 if(mode==='weekly'){const x=await weeklyService.weekly(date,signal);return {items:x.items,total:x.items.length,page:1,period:x.display_period};}
 if(mode==='search'){const x=await weeklyService.search(q,page,signal);return {...x,items:x.items.map(i=>i.repository),period:null};}
 return {...await weeklyService.favorites(page,signal),period:null};
 }});
 const mutation=useMutation({mutationFn:({id,enabled}:{id:string;enabled:boolean})=>weeklyService.favorite(id,enabled),onSettled:()=>client.invalidateQueries({queryKey:['repositories']})});
 return <><h1>{mode==='weekly'?'每周榜单':mode==='search'?'全局搜索':'我的收藏'}</h1>{result.data?.period&&<p>{result.data.period.period_start_date} · {result.data.period.status}</p>}{mode==='search'&&<SearchBox value={q} onSearch={value=>setParams({q:value})}/>}
 {mutation.isError&&<State kind="error" title="收藏操作失败"/>}
 {mode==='search'&&!q?<State kind="empty" title="请输入搜索关键词"/>:result.isPending?<State kind="loading" title="加载中"/>:result.isError?<State kind="error" title={result.error.message} retry={()=>void result.refetch()}/>:result.data.items.length===0?<State kind="empty" title="暂无项目"/>:<>{result.data.items.map(r=><article key={r.id}><small>#{r.metrics.rank??'—'} · {r.language??'未知语言'}</small><h2><Link to={'/project/'+encodeURIComponent(r.owner)+'/'+encodeURIComponent(r.name)}>{r.full_name}</Link></h2><p>{r.introduction.content??r.description??'暂无介绍'}</p><span>Stars {r.metrics.stars_total??'—'}</span> <Button disabled={mutation.isPending} onClick={()=>mutation.mutate({id:r.id,enabled:!r.favorite})}>{r.favorite?'取消收藏':'收藏'}</Button></article>)}{mode!=='weekly'&&<Pagination page={result.data.page} total={result.data.total} onChange={p=>setParams(old=>{const next=new URLSearchParams(old);next.set('page',String(p));return next})}/>}</>}</>
}
