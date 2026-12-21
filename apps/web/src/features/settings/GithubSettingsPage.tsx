import {useEffect,useState} from 'react';
import {useBlocker} from 'react-router-dom';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {captureDataEpoch,ApiError} from '../../services/http';
import {settingsService} from '../../services/settings';
import {Button,Confirm,State,Field,Toast} from '../../shared/WeeklyUI';
import type {GithubSettings,GithubUpdate} from '../../services/contracts';
import {beijingTime} from '../weekly/board';
import styles from './Settings.module.css';

const githubKey=['settings','github'];
type Action=GithubUpdate['token_action'];

function GithubForm({saved}:{saved:GithubSettings}){
  const client=useQueryClient();
  const [action,setAction]=useState<Action>('keep');
  const [token,setToken]=useState('');
  const [confirmClear,setConfirmClear]=useState(false);
  const [notice,setNotice]=useState('');
  const dirty=action!=='keep';
  const valid=action!=='replace'||/^[!-~]+$/.test(token.trim());
  const useSaved=action==='keep'&&saved.token_configured;
  const replacement=action==='replace'?token.trim():undefined;

  // 仅将随机标识交给 mutation，避免在缓存变量中保留明文凭证。
  const test=useMutation({
    gcTime:0,
    mutationFn:(draftId:string)=>settingsService.testGithub({
      draft_id:draftId,use_saved_token:useSaved,token:replacement,
    }),
  });
  const save=useMutation({
    gcTime:0,
    mutationFn:()=>settingsService.saveGithub({
      revision:saved.revision,token_action:action,token:replacement,
    }),
    onMutate:()=>captureDataEpoch(),
    onSuccess:(data,_vars,valid)=>{
      if(!valid?.())return;
      client.setQueryData(githubKey,data);
      test.reset();
      setAction('keep');
      setToken('');
      setConfirmClear(false);
      setNotice(data.token_configured?'GitHub Token 已保存':'GitHub Token 已清除');
    },
  });
  const blocker=useBlocker(({nextLocation})=>dirty&&
    (nextLocation.pathname!=='/settings'||new URLSearchParams(nextLocation.search).get('tab')!=='github'));
  useEffect(()=>{
    if(!dirty)return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue=true;};
    window.addEventListener('beforeunload',warn);
    return ()=>window.removeEventListener('beforeunload',warn);
  },[dirty]);

  // 直接保存期间收到的离开请求不排队，保存后仍停在本页。
  const [savingToLeave,setSavingToLeave]=useState(false);
  const lockNavigation=save.isPending&&!savingToLeave;
  useEffect(()=>{
    if(blocker.state==='blocked'&&lockNavigation)blocker.reset();
  },[blocker,lockNavigation]);
  const leaving=blocker.state==='blocked'&&!lockNavigation;
  function submit(){
    setSavingToLeave(leaving);
    save.mutate(undefined,{onSuccess:()=>{if(blocker.state==='blocked')blocker.proceed();}});
  }
  function edit(next:Action,value=''){
    test.reset();
    save.reset();
    setAction(next);
    setToken(value);
    setNotice('');
  }
  const result=test.data?.draft_id===test.variables?test.data:undefined;
  const saveError=save.isError&&<State kind="error" title={save.error instanceof ApiError && save.error.status===409?'配置版本冲突，请重新加载最新配置后保存':save.error.message}/>;
  return <section className={styles.panel}>
    <h2>GitHub 配置</h2>
    <p>当前 Token　{saved.token_mask??(saved.token_configured?'已配置':'未配置')}</p>
    <Field label="Token 操作">
      <select value={action} disabled={save.isPending} onChange={e=>{
        const value=e.target.value;
        if(value==='keep'||value==='replace'||value==='clear')edit(value);
      }}>
        <option value="keep">保留</option>
        <option value="replace">{saved.token_configured?'替换':'添加'}</option>
        <option value="clear" disabled={!saved.token_configured}>清除</option>
      </select>
    </Field>
    {action==='replace'&&<Field label="新 Token">
      <input type="password" autoComplete="off" spellCheck={false} value={token}
        disabled={save.isPending} onChange={e=>edit('replace',e.target.value)}/>
    </Field>}
    {!valid&&<small>请输入有效的 Token，不能包含空格或换行。</small>}
    <p className={styles.hint}>
      {useSaved?'使用已保存的 Token':action==='replace'?'使用当前输入的 Token':'匿名访问 GitHub'}，测试连接不会保存修改。
    </p>
    <Button disabled={!valid||save.isPending||test.isPending} onClick={()=>test.mutate(crypto.randomUUID())}>
      {test.isPending?'测试中…':'测试连接'}
    </Button>
    {result&&<div role={result.success?'status':'alert'} className={styles.result}>
      <strong>{result.message}</strong>{result.latency_ms!==null&&<span> · {result.latency_ms} 毫秒</span>}
      <p>剩余请求次数　{result.rate_limit_remaining??'未知'}</p>
      <p>额度重置时间（北京时间）　{beijingTime(result.rate_limit_reset_at)}</p>
    </div>}
    {test.isError&&<State kind="error" title={test.error.message}/>}
    <div className={styles.actions}>
      <Button className={styles.primary} disabled={!dirty||!valid||save.isPending}
        onClick={()=>action==='clear'?setConfirmClear(true):submit()}>{save.isPending?'保存中…':'保存'}</Button>
      <Button disabled={!dirty||save.isPending} onClick={()=>edit('keep')}>取消修改</Button>
    </div>
    {notice&&<Toast message={notice} onClose={()=>setNotice('')}/>}
    {leaving||confirmClear?<Confirm
      title={leaving?'GitHub 配置尚未保存':'确认清除 GitHub Token'}
      busy={save.isPending}
      confirmDisabled={!valid}
      confirmLabel={leaving?'保存并离开':'确认清除'}
      onConfirm={submit}
      onCancel={()=>{setConfirmClear(false);if(blocker.state==='blocked')blocker.reset();}}
      onDiscard={leaving?()=>{edit('keep');blocker.proceed();}:undefined}>
      {action==='clear'?<p>保存将清除已存 Token。后续请求将匿名访问 GitHub，正在执行的请求不受影响。</p>
        :<p>{valid?'离开前是否保存当前修改？':'输入的 Token 无效。请取消后修改，或放弃修改并离开。'}</p>}
      {saveError}
    </Confirm>:saveError}
  </section>;
}

export default function GithubSettingsPage(){
  const query=useQuery({
    queryKey:githubKey,queryFn:({signal})=>settingsService.github(signal),
    refetchOnWindowFocus:false,refetchOnReconnect:false,
  });
  if(query.isPending)return <State kind="loading" title="加载 GitHub 配置"/>;
  if(query.isError)return <State kind="error" title={query.error.message} retry={()=>void query.refetch()}/>;
  return <GithubForm saved={query.data}/>;
}
