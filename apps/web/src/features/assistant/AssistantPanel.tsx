import { Icon } from '../../shared/Icon';
import {useCallback,useEffect,useRef,useState} from 'react';
import {useQuery,useInfiniteQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {Link} from 'react-router-dom';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {chatService,subscribeGeneration} from '../../services/chat';
import {ApiError,captureDataEpoch} from '../../services/http';
import type {ActionGate,ContextSource,Generation,Readme} from '../../services/contracts';
import {Button,State,Pagination,Confirm} from '../../shared/WeeklyUI';
import './assistant.css';

type PanelProps={repositoryId:string;gate:ActionGate;readme:Readme};
const statusText={queued:'等待生成',running:'生成中',pending:'等待生成',streaming:'生成中',succeeded:'',failed:'生成失败',stopped:'已停止',interrupted:'生成中断'};
const errors:Record<string,string>={
  CREDENTIAL_REQUIRED:'模型鉴权失败，请检查密钥',UPSTREAM_UNAVAILABLE:'模型服务暂不可用，请稍后重试',
  INCOMPLETE_RESPONSE:'回答不完整，请重新生成',SAVE_FAILED:'回答保存失败，请先复制当前内容',
  CONTEXT_TOO_LARGE:'上下文过长，请缩短问题、新建会话或更换模型',
};

function Sources({sources,truncated}:{sources:ContextSource[];truncated?:boolean}){
  const doc=sources.find(s=>s.source_type==='readme'&&s.included);
  const version=doc && 'README v'+doc.source_version;
  return <small>来源 · {doc?.source_url?.startsWith('https://github.com/')
    ? <a href={doc.source_url} target="_blank" rel="noopener noreferrer">{version}</a>
    : version || '仅项目资料'}
    {doc?.source_identifier?.includes('旧缓存') && doc.source_identifier.replace('README','')}
    {(truncated || sources.some(s=>s.truncated)) && ' · 上下文已裁剪'}
  </small>;
}

function Answer({content}:{content:string}){
  const [copied,setCopied]=useState('');
  return <>
    <Markdown skipHtml remarkPlugins={[remarkGfm]} components={{
      a:({href,children})=><a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
      img:({alt})=><span>{alt}</span>,
    }}>{content}</Markdown>
    {content && <Button onClick={async()=>{
      try{await navigator.clipboard.writeText(content);setCopied('已复制');}
      catch{setCopied('请手动复制');}
    }}>{copied || '复制回答'}</Button>}
  </>;
}

function Conversation({id,repositoryId,gate,readme,onDeleted}:PanelProps & {id:string;onDeleted:()=>void}){
  const client=useQueryClient();
  const [draft,setDraft]=useState('');
  const [active,setActive]=useState<Generation|null>(null);
  const [streamError,setStreamError]=useState(false);
  const streamRevision=useRef(0);
  const actionLock=useRef(false);
  const session=useQuery({queryKey:['session',id],queryFn:({signal})=>chatService.session(id,signal)});
  const matches=session.data?.repository_id===repositoryId;
  const models=useQuery({queryKey:['models'],queryFn:({signal})=>chatService.models(signal)});
  const messages=useInfiniteQuery({queryKey:['messages',id],enabled:matches,initialPageParam:undefined as number|undefined,
    queryFn:({pageParam,signal})=>chatService.messages(id,pageParam,signal),getNextPageParam:last=>last.has_more?last.next_cursor??undefined:undefined});
  const restored=matches?session.data?.active_generation_id:null;
  const runningId=active?.status==='running'||active?.status==='queued' ? active.id : restored!==active?.id ? restored : null;
  const live=active?.id===runningId ? active : null;
  const finished=active&&!runningId ? active : null;
  const awaitingSaved=finished?.status==='succeeded' && !messages.data?.pages.some(p=>p.items.some(m=>m.active_generation_id===finished.id&&m.status==='succeeded'));

  useEffect(()=>{
    if((session.data&&!matches)||(session.error instanceof ApiError&&session.error.status===404))onDeleted();
  },[session.data,matches,session.error,onDeleted]);
  useEffect(()=>{
    if(!active?.id)return;
    void client.invalidateQueries({queryKey:['session',id]});
    void client.invalidateQueries({queryKey:['messages',id]});
    void client.invalidateQueries({queryKey:['sessions',repositoryId]});
  },[active?.id,finished?.id,client,id,repositoryId]);
  useEffect(()=>{
    if(!runningId)return;
    setStreamError(false);
    return subscribeGeneration(runningId,(kind,event)=>{
      if(kind==='heartbeat')return;
      streamRevision.current++;
      setStreamError(false);
      if(kind==='reset' && event.status==='deleted'){onDeleted();return;}
      if(event.generation)setActive(event.generation);
      else if(event.partial_content!=null)setActive(old=>old?.id===runningId?{...old,partial_content:event.partial_content!}:old);
    },()=>setStreamError(true));
  },[runningId,onDeleted]);
  // EventSource 自动重连，断开期间仍从服务端恢复进度和终态。
  useEffect(()=>{
    if(!runningId||!streamError)return;
    const controller=new AbortController();
    let pending=false;
    const timer=setInterval(async()=>{
      if(pending||controller.signal.aborted)return;
      pending=true;
      const revision=streamRevision.current;
      try{
        const value=await chatService.generation(runningId,controller.signal);
        if(!controller.signal.aborted && revision===streamRevision.current)setActive(value);
      }catch(error){
        if(!controller.signal.aborted && error instanceof ApiError && error.status===404)onDeleted();
      }finally{pending=false;}
    },2000);
    return ()=>{clearInterval(timer);controller.abort();};
  },[runningId,streamError,onDeleted]);

  const action=useMutation({mutationFn:async(op:{kind:'send';content:string;key:string}|{kind:'regenerate';messageId:string;key:string}|{kind:'stop';generationId:string}|{kind:'model';modelId:string})=>{
    if(op.kind==='model'){await chatService.model(id,op.modelId);return null;}
    if(op.kind==='stop')return chatService.stop(op.generationId);
    if(op.kind==='send')return chatService.send(id,op.content,op.key);
    return chatService.regenerate(id,op.messageId,op.key);
  },onMutate:()=>captureDataEpoch(),onSettled:()=>{actionLock.current=false;},onSuccess:(value,op,valid)=>{if(!valid?.())return;if(op.kind==='model')void client.invalidateQueries({queryKey:['session',id]});if(value)setActive(value);if(op.kind==='send')setDraft('');}});
  function submit(op:NonNullable<typeof action.variables>){if(actionLock.current||action.isPending)return;actionLock.current=true;action.mutate(op);}
  const items=matches ? (messages.data?.pages.flatMap(p=>p.items)??[]).sort((a,b)=>a.sequence_no-b.sequence_no) : [];
  const last=items.at(-1);
  const previous=last?.sources.find(s=>s.source_type==='readme'&&s.included);
  const selected=session.data?.selected_model_id??'';
  const available=models.data?.filter(m=>m.enabled)??[];
  const modelReady=!session.data?.requires_model_selection && available.some(m=>m.id===selected);
  const canSend=gate.allowed && modelReady && !runningId && !action.isPending && matches && messages.isSuccess;
  const errorCode=action.error instanceof ApiError ? action.error.code : finished?.error_code;
  const retry=action.error instanceof ApiError && action.error.status===0 ? action.variables : null;
  function send(content:string){
    if(!canSend||!content)return;
    const key=retry?.kind==='send'&&retry.content===content?retry.key:crypto.randomUUID();
    submit({kind:'send',content,key});
  }

  const log=useRef<HTMLDivElement>(null);
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight;},[last?.id,last?.status,live?.partial_content]);
  return <>
    {session.isError&&<State kind="error" title={session.error.message} retry={()=>void session.refetch()}/>}
    {models.isError&&<State kind="error" title={models.error.message} retry={()=>void models.refetch()}/>}
    <div className="gw-toolbar gw-assistant-model-row">
      <label>模型 <select aria-label="模型" value={modelReady?selected:''} disabled={!!runningId||action.isPending||!models.isSuccess||!session.isSuccess} onChange={e=>submit({kind:'model',modelId:e.target.value})}>
        <option value="" disabled>请选择可用模型</option>
        {available.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}
      </select></label>
      {gate.allowed && models.isSuccess && session.isSuccess && !modelReady && <span>{session.data.selected_model_name && session.data.selected_model_name+' 已不可用，'}请选择模型</span>}
      {gate.allowed && (!available.length && models.isSuccess || errorCode==='CREDENTIAL_REQUIRED') && <Link to="/settings?tab=models">配置 AI 模型</Link>}
      {previous && readme.usable_for_chat && previous.source_version!==String(readme.content_version) && <span>后续回答将使用新版 README v{readme.content_version}</span>}
    </div>
    <div className="gw-chat-log" ref={log}>
      {messages.isPending?<State kind="loading" title="加载历史消息"/>:messages.isError?<State kind="error" title={messages.error.message} retry={()=>void messages.refetch()}/>:<>
        {messages.hasNextPage&&<Button disabled={messages.isFetchingNextPage} onClick={()=>void messages.fetchNextPage()}>加载更早消息</Button>}
        {items.map(m=>m.role==='user'?<p key={m.id} className="gw-question">{m.content}</p>:
          m.status!=='pending'&&m.status!=='streaming'&&<article key={m.id} aria-label="AI 回答">
            <strong>{m.model_name || 'AI'} {statusText[m.status]}</strong> <Sources sources={m.sources}/>
            <Answer key={m.active_generation_id} content={m.content}/>
          </article>)}
      </>}
      {runningId && <article aria-label="正在生成" aria-live="polite">
        <strong>{live?.status==='queued'?'等待生成':'生成中'}</strong> {live && <Sources sources={live.sources} truncated={live.context_truncated}/>}
        {live?.limited_context && <p>现有项目资料有限</p>}
        <p>{live?.partial_content || (last?.status==='streaming'?last.content:'')}</p>
      </article>}
    </div>
    {runningId && streamError && <p role="status">连接中断，正在恢复回答…</p>}
    {finished?.generation_type==='regenerate' && finished.status!=='succeeded' && last?.content && <p role="status">{statusText[finished.status]}，已保留原回答</p>}
    {(action.isError||errorCode) && <p role="alert">{(errorCode && errors[errorCode]) || action.error?.message || '生成失败，请重试'}</p>}
    {awaitingSaved && finished && <article aria-label="正在同步回答"><p role="status">正在同步已生成的回答…</p><Answer content={finished.partial_content}/><Button onClick={()=>void messages.refetch()}>重新同步</Button></article>}
    {finished?.error_code==='SAVE_FAILED' && finished.partial_content!==last?.content && <Answer content={finished.partial_content}/>}
    {!draft && !items.length && canSend && <div className="gw-toolbar">
      {['这个项目能做什么？','如何安装和使用？'].map(q=><Button key={q} onClick={()=>send(q)}>{q}</Button>)}
    </div>}
    <textarea aria-label="输入问题" placeholder="针对这个项目提问，Enter 发送，Shift + Enter 换行" value={draft} disabled={action.isPending} onChange={e=>setDraft(e.target.value)}
      onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send(draft.trim());}}}/>
    <div className="gw-toolbar gw-assistant-actions">
      <Button className="gw-send" disabled={!canSend||!draft.trim()} onClick={()=>send(draft.trim())}>发送</Button>
      {runningId && <Button disabled={action.isPending} onClick={()=>submit({kind:'stop',generationId:runningId})}>停止生成</Button>}
      {last?.role==='assistant' && !runningId && <Button disabled={!canSend} onClick={()=>submit({kind:'regenerate',messageId:last.id,key:retry?.kind==='regenerate'&&retry.messageId===last.id?retry.key:crypto.randomUUID()})}>重新生成</Button>}
    </div>
  </>;
}

export default function FloatingAssistant({ openOnEntry, ...props }: PanelProps & { openOnEntry: boolean }) {
  const [state, setState] = useState<'idle' | 'open' | 'hidden'>(openOnEntry ? 'open' : 'idle');
  const launcher = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const open = state === 'open';

  function minimize() {
    setState('hidden');
    launcher.current?.focus({ preventScroll: true });
  }

  useEffect(() => {
    if (openOnEntry) setState('open');
  }, [openOnEntry]);

  useEffect(() => {
    if (!open) return;
    panel.current?.focus({ preventScroll: true });
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !event.isComposing && !event.defaultPrevented &&
          !document.querySelector('dialog[open]')) minimize();
    }
    document.addEventListener('keydown', escape);
    return () => document.removeEventListener('keydown', escape);
  }, [open]);

  const label = open ? '收起 AI 助手' : '打开 AI 助手';
  return (
    <div className="gw-floating-assistant">
      <button type="button" className="gw-chat-launcher" ref={launcher}
        aria-expanded={open} aria-controls="gw-chat-window" aria-label={label} title={label}
        onClick={() => open ? minimize() : setState('open')}>
        {open ? <span aria-hidden="true">×</span> : <Icon name="chat" size={26} />}
      </button>
      <div id="gw-chat-window" ref={panel} hidden={!open} tabIndex={-1}
        role="dialog" aria-label="项目 AI 助手">
        {state !== 'idle' && <AssistantPanel {...props} />}
      </div>
    </div>
  );
}

function AssistantPanel(props:PanelProps){
  const {repositoryId,readme,gate}=props;
  const client=useQueryClient();
  const [page,setPage]=useState(1);
  const storageKey='github-weekly:session:'+repositoryId;
  const [selected,setSelected]=useState(()=>sessionStorage.getItem(storageKey));
  const [deleting,setDeleting]=useState<string|null>(null);
  const sessions=useQuery({queryKey:['sessions',repositoryId,page],queryFn:({signal})=>chatService.sessions(repositoryId,page,signal)});
  const list=sessions.data?.items??[];
  const id=selected??list.find(s=>s.active_generation_id)?.id??list[0]?.id;
  function select(value:string|null){
    if(value)sessionStorage.setItem(storageKey,value);
    else sessionStorage.removeItem(storageKey);
    setSelected(value);
  }
  const onDeleted=useCallback(()=>{
    sessionStorage.removeItem(storageKey);
    setSelected(null);setDeleting(null);setPage(1);
    void client.invalidateQueries({queryKey:['sessions',repositoryId]});
  },[client,repositoryId,storageKey]);
  const create=useMutation({mutationFn:()=>chatService.create(repositoryId),onMutate:()=>captureDataEpoch(),onSuccess:(s,_vars,valid)=>{if(!valid?.())return;
    select(s.id);setPage(1);
    return client.invalidateQueries({queryKey:['sessions',repositoryId]});
  }});
  const remove=useMutation({mutationFn:chatService.delete,onMutate:()=>captureDataEpoch(),onSuccess:(_data,_vars,valid)=>{if(valid?.())onDeleted();}});
  return <section id="assistant" aria-label="AI 助手" className="gw-chat">
    <header className="gw-assistant-header">
      <div className="gw-assistant-title-row">
        <h2>AI 助手</h2>

        {gate.allowed && (
          <Button
            disabled={create.isPending}
            onClick={() => create.mutate()}
          >
            {create.isPending ? '创建中…' : '新建会话'}
          </Button>
        )}
      </div>

      {(list.length > 0 || id) && (
        <div className="gw-assistant-session-row">
          {list.length > 0 && (
            <select
              aria-label="历史会话"
              disabled={create.isPending}
              value={id}
              onChange={event => select(event.target.value)}
            >
              {id && !list.some(item => item.id === id) && (
                <option value={id}>当前会话</option>
              )}

              {list.map(item => (
                <option key={item.id} value={item.id}>
                  {item.title}
                  {item.active_generation_id ? ' · 生成中' : ''}
                </option>
              ))}
            </select>
          )}

          {id && (
            <Button
              disabled={remove.isPending || create.isPending}
              onClick={() => setDeleting(id)}
            >
              {remove.isPending ? '删除中…' : '删除会话'}
            </Button>
          )}
        </div>
      )}
    </header>
    <small>{readme.usable_for_chat ? <>基于项目资料和 README v{readme.content_version}{readme.fetch_status!=='succeeded'&&'（旧缓存）'}</> : '暂无可用 README，仅基于项目资料回答'} · 不读取源码</small>
    {!gate.allowed && <p>{gate.message??'暂不可使用 AI 助手'} {gate.reason_code==='MODEL_NOT_CONFIGURED' && <Link to="/settings?tab=models">配置 AI 模型</Link>}</p>}
    {sessions.isPending?<State kind="loading" title="加载会话"/>:sessions.isError?<State kind="error" title={sessions.error.message} retry={()=>void sessions.refetch()}/>:
      sessions.data.total>sessions.data.page_size&&<Pagination page={page} total={sessions.data.total} size={sessions.data.page_size} onChange={p=>{setPage(p);select(null);}}/>}
    {id && <div inert={create.isPending}><Conversation key={id} id={id} onDeleted={onDeleted} {...props}/></div>}
    {deleting && <Confirm title="删除会话" busy={remove.isPending} onCancel={()=>setDeleting(null)} onConfirm={()=>remove.mutate(deleting)}>将停止该会话的生成任务并删除历史消息。{remove.isError&&<p role="alert">{remove.error.message}</p>}</Confirm>}
    {create.isError&&<State kind="error" title={create.error.message}/>}
  </section>;
}
