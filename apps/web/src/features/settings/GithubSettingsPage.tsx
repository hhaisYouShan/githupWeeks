import {useState,useRef} from 'react';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {settingsService} from '../../services/settings';
import {Button,State,Field} from '../../shared/WeeklyUI';
import type {GithubSettings,GithubUpdate} from '../../services/contracts';
function GithubForm({saved}:{saved:GithubSettings}){
 const client=useQueryClient();const [action,setAction]=useState<GithubUpdate['token_action']>('keep');const [token,setToken]=useState('');const [draftId,setDraftId]=useState(()=>crypto.randomUUID());const current=useRef(draftId);
 const change=()=>{const id=crypto.randomUUID();current.current=id;setDraftId(id);};
 const save=useMutation({mutationFn:()=>settingsService.saveGithub({revision:saved.revision,token_action:action,token:action==='replace'?token:undefined}),onSuccess:data=>{client.setQueryData(['settings','github'],data);setToken('');setAction('keep');change();}});
 const test=useMutation({mutationFn:()=>settingsService.testGithub({draft_id:draftId,use_saved_token:action==='keep',token:action==='replace'?token:undefined})});
 const valid=action!=='replace'||!!token.trim();
 return <section><p>当前 Token：{saved.token_mask??'未配置'}</p><Field label="Token 操作"><select value={action} disabled={save.isPending} onChange={e=>{const value=e.target.value;if(value==='keep'||value==='replace'||value==='clear'){setAction(value);setToken('');change();}}}><option value="keep">保留</option><option value="replace">替换</option><option value="clear">清除</option></select></Field>{action==='replace'&&<Field label="新 Token"><input type="password" autoComplete="off" value={token} disabled={save.isPending} onChange={e=>{setToken(e.target.value);change();}}/></Field>}
 <Button disabled={!valid||save.isPending||test.isPending||action==='clear'||(action==='keep'&&!saved.token_configured)} onClick={()=>test.mutate()}>测试连接</Button><Button disabled={!valid||save.isPending||action==='keep'} onClick={()=>save.mutate()}>保存</Button><Button disabled={save.isPending} onClick={()=>{setAction('keep');setToken('');change();}}>取消修改</Button>
 {test.data?.draft_id===current.current&&<p role="status">{test.data.success?'连接成功：':'连接失败：'}{test.data.message}</p>}{test.isError&&test.variables===undefined&&<State kind="error" title={test.error.message}/>}
 {save.isError&&<State kind="error" title={save.error.message}/>}</section>;
}
export default function GithubSettingsPage(){
 const query=useQuery({queryKey:['settings','github'],queryFn:({signal})=>settingsService.github(signal)});
 if(query.isPending)return <State kind="loading" title="加载 GitHub 配置"/>;
 if(query.isError)return <State kind="error" title={query.error.message} retry={()=>void query.refetch()}/>;
 return <GithubForm saved={query.data}/>;
}
