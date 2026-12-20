import {useState} from 'react';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {settingsService} from '../../services/settings';
import type {ModelConfig,ModelDraft,ModelSelection,Provider} from '../../services/contracts';
import {Button,State,Field,Confirm} from '../../shared/WeeklyUI';
const providers:Provider[]=['deepseek','ollama','openai_compatible'];
function ModelForm({model,onClose}:{model?:ModelConfig;onClose:()=>void}){
 const client=useQueryClient();
 const [draft,setDraft]=useState<ModelDraft>(()=>({name:model?.name??'',provider:model?.provider??'openai_compatible',base_url:model?.base_url??'',model_name:model?.model_name??'',enabled:model?.enabled??true,parameters:model?.parameters??{},key_action:'keep'}));
 const [draftId,setDraftId]=useState(()=>crypto.randomUUID());
 const update=(patch:Partial<ModelDraft>)=>{setDraft(d=>({...d,...patch}));setDraftId(crypto.randomUUID());};
 const save=useMutation({mutationFn:()=>model?settingsService.updateModel(model.id,model.revision,draft):settingsService.createModel(draft),onSuccess:()=>{void client.invalidateQueries({queryKey:['models']});void client.invalidateQueries({queryKey:['settings','selection']});onClose();}});
 const test=useMutation({mutationFn:()=>settingsService.testModel(draft,draftId,model?.id)});
 const valid=!!draft.name.trim()&&!!draft.model_name.trim()&&/^https?:\/\//i.test(draft.base_url)&&(draft.key_action!=='replace'||!!draft.api_key?.trim());
 return <section><h3>{model?'编辑模型':'添加模型'}</h3><fieldset disabled={save.isPending}><Field label="名称"><input value={draft.name} onChange={e=>update({name:e.target.value})}/></Field><Field label="提供商"><select value={draft.provider} onChange={e=>{const p=providers.find(p=>p===e.target.value);if(p)update({provider:p});}}>{providers.map(p=><option key={p}>{p}</option>)}</select></Field><Field label="Base URL"><input type="url" value={draft.base_url} onChange={e=>update({base_url:e.target.value})}/></Field><Field label="模型标识"><input value={draft.model_name} onChange={e=>update({model_name:e.target.value})}/></Field><label><input type="checkbox" checked={draft.enabled} onChange={e=>update({enabled:e.target.checked})}/>启用</label><p>密钥：{model?.key_mask??'未配置'}</p><Field label="密钥操作"><select value={draft.key_action} onChange={e=>{const v=e.target.value;if(v==='keep'||v==='replace'||v==='clear')update({key_action:v,api_key:undefined});}}><option value="keep">保留</option><option value="replace">替换</option><option value="clear">清除</option></select></Field>{draft.key_action==='replace'&&<Field label="API Key"><input type="password" autoComplete="off" value={draft.api_key??''} onChange={e=>update({api_key:e.target.value})}/></Field>}</fieldset>
 <Button disabled={!valid||test.isPending||save.isPending} onClick={()=>test.mutate()}>测试连接</Button><Button disabled={!valid||save.isPending} onClick={()=>save.mutate()}>保存</Button><Button disabled={save.isPending} onClick={onClose}>取消</Button>{test.data?.draft_id===draftId&&<p role="status">{test.data.success?'成功：':'失败：'}{test.data.message}</p>}{test.isError&&<State kind="error" title={test.error.message}/>} {save.isError&&<State kind="error" title={save.error.message}/>}</section>;
}
function SelectionForm({saved,models}:{saved:ModelSelection;models:ModelConfig[]}){
 const client=useQueryClient();const [draft,setDraft]=useState(saved);
 const save=useMutation({mutationFn:()=>settingsService.saveSelection(draft),onSuccess:data=>{setDraft(data);client.setQueryData(['settings','selection'],data);}});
 return <section><h3>默认模型</h3><Field label="默认问答模型"><select disabled={save.isPending} value={draft.default_chat_model_id??''} onChange={e=>setDraft(d=>({...d,default_chat_model_id:e.target.value||null}))}><option value="">未配置</option>{models.filter(m=>m.enabled).map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></Field><Field label="介绍生成模型"><select disabled={save.isPending} value={draft.introduction_model_id??''} onChange={e=>setDraft(d=>({...d,introduction_model_id:e.target.value||null}))}><option value="">跟随默认模型</option>{models.filter(m=>m.enabled).map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></Field><Button disabled={save.isPending} onClick={()=>save.mutate()}>保存选择</Button>{save.isError&&<State kind="error" title={save.error.message}/>}</section>;
}
export default function ModelSettingsPage(){
 const client=useQueryClient();const [editing,setEditing]=useState<string|null>(null);const [deleting,setDeleting]=useState<ModelConfig|null>(null);const [replacement,setReplacement]=useState('');
 const models=useQuery({queryKey:['models'],queryFn:({signal})=>settingsService.models(signal)});
 const selection=useQuery({queryKey:['settings','selection'],queryFn:({signal})=>settingsService.selection(signal)});
 const detail=useQuery({queryKey:['settings','model',editing],enabled:!!editing&&editing!=='new',queryFn:({signal})=>settingsService.model(editing!,signal)});
 const remove=useMutation({mutationFn:(m:ModelConfig)=>settingsService.deleteModel(m.id,{revision:m.revision,replacement_default_id:selection.data?.default_chat_model_id===m.id?replacement||null:undefined,replacement_introduction_id:selection.data?.introduction_model_id===m.id?replacement||null:undefined}),onSuccess:()=>{setDeleting(null);void client.invalidateQueries({queryKey:['models']});void client.invalidateQueries({queryKey:['settings','selection']});}});
 if(models.isPending)return <State kind="loading" title="加载模型"/>;
 if(models.isError)return <State kind="error" title={models.error.message} retry={()=>void models.refetch()}/>;
 const alternatives=models.data.filter(m=>m.enabled&&m.id!==deleting?.id);
 const referenced=!!deleting&&(selection.data?.default_chat_model_id===deleting.id||selection.data?.introduction_model_id===deleting.id);
 return <><p>首次启用模型后，会为尚未生成介绍的项目自动补齐中文介绍。所选模型会收到仓库名称、描述、语言、标签、许可证和 README 摘录。使用云端模型可能产生费用。</p>
 <Button onClick={()=>setEditing('new')}>添加模型</Button>{models.data.map(m=><article key={m.id}><strong>{m.name}</strong> · {m.provider} · {m.enabled?'启用':'禁用'} · {m.connection_status}<Button onClick={()=>setEditing(m.id)}>编辑</Button><Button disabled={m.in_use||!selection.isSuccess||remove.isPending} onClick={()=>{setDeleting(m);setReplacement('');}}>删除</Button></article>)}
 {editing==='new'?<ModelForm key="new" onClose={()=>setEditing(null)}/>:editing&&(detail.isPending?<State kind="loading" title="加载模型详情"/>:detail.isError?<State kind="error" title={detail.error.message} retry={()=>void detail.refetch()}/>:<ModelForm key={detail.data.id} model={detail.data} onClose={()=>setEditing(null)}/>)}
 {selection.isSuccess?<SelectionForm key={selection.data.revision} saved={selection.data} models={models.data}/>:selection.isError?<State kind="error" title={selection.error.message} retry={()=>void selection.refetch()}/>:<State kind="loading" title="加载默认模型"/>}
 {deleting&&<Confirm title="删除模型" busy={remove.isPending} onCancel={()=>setDeleting(null)} onConfirm={()=>{if(!referenced||!alternatives.length||replacement)remove.mutate(deleting);}}>删除 {deleting.name}，历史消息保留。{referenced&&alternatives.length>0&&<Field label="替代模型（必选）"><select value={replacement} onChange={e=>setReplacement(e.target.value)}><option value="">请选择</option>{alternatives.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></Field>}{remove.isError&&<p role="alert">{remove.error.message}</p>}</Confirm>}</>;
}
