import {useEffect,useState} from 'react';
import {useQuery,useInfiniteQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import Markdown from 'react-markdown';
import {chatService,subscribeGeneration} from '../../services/chat';
import type {Generation} from '../../services/contracts';
import {Button,State,Pagination,Confirm} from '../../shared/WeeklyUI';

function Conversation({id,allowed}:{id:string;allowed:boolean}){
 const client=useQueryClient();
 const [draft,setDraft]=useState('');
 const [active,setActive]=useState<Generation|null>(null);
 const [streamError,setStreamError]=useState(false);
 const session=useQuery({queryKey:['session',id],queryFn:({signal})=>chatService.session(id,signal)});
 const models=useQuery({queryKey:['models'],queryFn:({signal})=>chatService.models(signal)});
 const messages=useInfiniteQuery({queryKey:['messages',id],initialPageParam:undefined as number|undefined,queryFn:({pageParam,signal})=>chatService.messages(id,pageParam,signal),getNextPageParam:last=>last.has_more?last.next_cursor??undefined:undefined});
 const generationId=active?.id??session.data?.active_generation_id??null;
 const generation=useQuery({queryKey:['generation',generationId],enabled:!!generationId,queryFn:({signal})=>chatService.generation(generationId!,signal)});
 const current=active??generation.data;
 const running=current?.status==='running'||current?.status==='queued'||(!!generationId&&!current);
 const refresh=()=>Promise.all([client.invalidateQueries({queryKey:['session',id]}),client.invalidateQueries({queryKey:['messages',id]})]);
 useEffect(()=>{
  if(!generationId)return;
  return subscribeGeneration(generationId,(kind,event)=>{
   setStreamError(false);
   if(event.generation)setActive(event.generation);
   else if(event.partial_content!==null)setActive(old=>old?{...old,partial_content:event.partial_content??old.partial_content}:old);
   else if(kind==='delta')setActive(old=>old?{...old,partial_content:old.partial_content+(event.delta??'')}:old);
   if(kind==='terminal'||kind==='reset'){
    void client.invalidateQueries({queryKey:['session',id]});
    void client.invalidateQueries({queryKey:['messages',id]});
    void client.invalidateQueries({queryKey:['generation',generationId]});
    if(!event.generation)setActive(null);
   }
  },()=>setStreamError(true));
 },[generationId,id,client]);
 useEffect(()=>{if(generation.data)setActive(old=>old?.id===generation.data.id?old:generation.data);},[generation.data]);
 const action=useMutation({mutationFn:async(op:{kind:'send';content:string}|{kind:'regenerate';messageId:string}|{kind:'stop';generationId:string}|{kind:'model';modelId:string})=>{
  if(op.kind==='model'){await chatService.model(id,op.modelId);return null;}
  if(op.kind==='stop')return chatService.stop(op.generationId);
  if(op.kind==='send')return chatService.send(id,op.content,crypto.randomUUID());
  return chatService.regenerate(id,op.messageId,crypto.randomUUID());
 },onSuccess:(value,op)=>{if(value)setActive(value);if(op.kind==='send')setDraft('');void refresh();}});
 const items=(messages.data?.pages.flatMap(p=>p.items)??[]).sort((a,b)=>a.sequence_no-b.sequence_no);
 const last=items.at(-1);
 const selected=session.data?.selected_model_id??'';
 const modelAvailable=!!models.data?.some(m=>m.id===selected&&m.enabled);
 const canSend=allowed&&modelAvailable&&!running&&!action.isPending&&session.isSuccess;
 return <section><h3>{session.data?.title??'会话'}</h3>
 {session.isError&&<State kind="error" title={session.error.message} retry={()=>void session.refetch()}/>}
 {models.isError&&<State kind="error" title={models.error.message} retry={()=>void models.refetch()}/>}
 <label>模型 <select value={modelAvailable?selected:''} disabled={running||action.isPending||!models.isSuccess} onChange={e=>action.mutate({kind:'model',modelId:e.target.value})}><option value="" disabled>请选择可用模型</option>{models.data?.filter(m=>m.enabled).map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></label>
 {messages.isPending?<State kind="loading" title="加载历史消息"/>:messages.isError?<State kind="error" title={messages.error.message} retry={()=>void messages.refetch()}/>:<>{messages.hasNextPage&&<Button disabled={messages.isFetchingNextPage} onClick={()=>void messages.fetchNextPage()}>加载更早消息</Button>}{items.map(m=><article key={m.id}><strong>{m.role==='user'?'我':'AI'} · {m.status}</strong><Markdown skipHtml>{m.content}</Markdown></article>)}</>}
 {running&&<article aria-live="polite"><strong>生成中</strong><Markdown skipHtml>{current?.partial_content??''}</Markdown></article>}
 {streamError&&<State kind="error" title="流连接中断，正在尝试恢复" retry={()=>void generation.refetch()}/>}
 {action.isError&&<State kind="error" title={action.error.message}/>}
 <textarea aria-label="输入问题" value={draft} disabled={action.isPending} onChange={e=>setDraft(e.target.value)}/>
 <Button disabled={!canSend||!draft.trim()} onClick={()=>action.mutate({kind:'send',content:draft.trim()})}>发送</Button>
 {running&&generationId&&<Button disabled={action.isPending} onClick={()=>action.mutate({kind:'stop',generationId})}>停止生成</Button>}
 {last?.role==='assistant'&&<Button disabled={!canSend} onClick={()=>action.mutate({kind:'regenerate',messageId:last.id})}>重新生成</Button>}
 </section>;
}
export default function AssistantPanel({repositoryId,allowed}:{repositoryId:string;allowed:boolean}){
 const client=useQueryClient();const [page,setPage]=useState(1);const [selected,setSelected]=useState<string|null>(null);const [deleting,setDeleting]=useState(false);
 const sessions=useQuery({queryKey:['sessions',repositoryId,page],queryFn:({signal})=>chatService.sessions(repositoryId,page,signal)});
 const id=selected??sessions.data?.items[0]?.id??null;
 const create=useMutation({mutationFn:()=>chatService.create(repositoryId),onSuccess:s=>{setSelected(s.id);setPage(1);void client.invalidateQueries({queryKey:['sessions',repositoryId]});}});
 const remove=useMutation({mutationFn:(sessionId:string)=>chatService.delete(sessionId),onSuccess:()=>{setSelected(null);setDeleting(false);void client.invalidateQueries({queryKey:['sessions',repositoryId]});}});
 return <section><h2>AI 助手</h2><Button disabled={!allowed||create.isPending} onClick={()=>create.mutate()}>新建会话</Button>
 {sessions.isPending?<State kind="loading" title="加载会话"/>:sessions.isError?<State kind="error" title={sessions.error.message} retry={()=>void sessions.refetch()}/>:<><select aria-label="历史会话" value={id??''} onChange={e=>setSelected(e.target.value)}><option value="" disabled>选择会话</option>{sessions.data.items.map(s=><option key={s.id} value={s.id}>{s.title}</option>)}</select><Pagination page={page} total={sessions.data.total} size={sessions.data.page_size} onChange={p=>{setPage(p);setSelected(null);}}/></>}
 {id&&<><Button disabled={remove.isPending} onClick={()=>setDeleting(true)}>删除会话</Button><Conversation key={id} id={id} allowed={allowed}/></>}
 {deleting&&id&&<Confirm title="删除会话" busy={remove.isPending} onCancel={()=>setDeleting(false)} onConfirm={()=>remove.mutate(id)}>将停止该会话的生成任务并删除历史消息。{remove.isError&&<p role="alert">{remove.error.message}</p>}</Confirm>}
 {create.isError&&<State kind="error" title={create.error.message}/>}</section>;
}
