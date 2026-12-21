import {useState,useEffect} from 'react';
import {useBlocker} from 'react-router-dom';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {captureDataEpoch,ApiError} from '../../services/http';
import {settingsService} from '../../services/settings';
import type {ModelConfig,ModelDraft,ModelSelection,Provider} from '../../services/contracts';
import {Button,State,Field,Confirm} from '../../shared/WeeklyUI';
const connectionLabels: Record<ModelConfig['connection_status'],string>={untested:'未测试',succeeded:'连接成功',failed:'连接失败'};
async function refreshModelBusiness(client:ReturnType<typeof useQueryClient>){await Promise.all(['models','settings','collection','repositories','project','session','sessions'].map(key=>client.invalidateQueries({queryKey:[key]})));}
const providers:Provider[]=['deepseek','ollama','openai_compatible'];
function ModelForm({model,onClose}:{model?:ModelConfig;onClose:()=>void}){
 const client=useQueryClient();
 const [draft,setDraft]=useState<ModelDraft>(()=>({name:model?.name??'',provider:model?.provider??'openai_compatible',base_url:model?.base_url??'',model_name:model?.model_name??'',enabled:model?.enabled??true,parameters:model?.parameters??{},key_action:'keep'}));
 const [dirty,setDirty]=useState(false);
 const [discard,setDiscard]=useState(false);
 const blocker=useBlocker(({currentLocation,nextLocation})=>dirty&&(currentLocation.pathname!==nextLocation.pathname||currentLocation.search!==nextLocation.search));
 useEffect(()=>{if(!dirty)return;const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue=true;};window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn);},[dirty]);
 const [draftId,setDraftId]=useState(()=>crypto.randomUUID());
 const update=(patch:Partial<ModelDraft>)=>{setDirty(true);test.reset();setDraft(d=>({...d,...patch}));setDraftId(crypto.randomUUID());};
 const save=useMutation({
   gcTime:0,
   mutationFn:()=>{
     const payload:ModelDraft={
       ...draft,
       tested_draft_id:
         test.data?.draft_id===draftId
           ?draftId
           :undefined,
     };
     return model
       ?settingsService.updateModel(model.id,model.revision,payload)
       :settingsService.createModel(payload);
   },
   onMutate:()=>captureDataEpoch(),
   onSuccess:(_data,_vars,valid)=>{if(!valid?.())return;setDirty(false);void refreshModelBusiness(client);onClose();},
 });
 const test=useMutation({gcTime:0,mutationFn:()=>settingsService.testModel(draft,draftId,model?.id)});
 const valid=!!draft.name.trim()&&!!draft.model_name.trim()&&/^https?:\/\//i.test(draft.base_url)&&(draft.key_action!=='replace'||!!draft.api_key?.trim());
 return <section><h3>{model?'编辑模型':'添加模型'}</h3><fieldset disabled={save.isPending}><Field label="名称"><input value={draft.name} onChange={e=>update({name:e.target.value})}/></Field><Field label="提供商"><select value={draft.provider} onChange={e=>{const p=providers.find(p=>p===e.target.value);if(p)update({provider:p});}}>{providers.map(p=><option key={p}>{p}</option>)}</select></Field><Field label="Base URL"><input type="url" value={draft.base_url} onChange={e=>update({base_url:e.target.value})}/></Field><Field label="模型标识"><input value={draft.model_name} onChange={e=>update({model_name:e.target.value})}/></Field><label><input type="checkbox" checked={draft.enabled} onChange={e=>update({enabled:e.target.checked})}/>启用</label><p>密钥：{model?.key_mask??'未配置'}</p><Field label="密钥操作"><select value={draft.key_action} onChange={e=>{const v=e.target.value;if(v==='keep'||v==='replace'||v==='clear')update({key_action:v,api_key:undefined});}}><option value="keep">保留</option><option value="replace">替换</option><option value="clear">清除</option></select></Field>{draft.key_action==='replace'&&<Field label="API Key"><input type="password" autoComplete="off" value={draft.api_key??''} onChange={e=>update({api_key:e.target.value})}/></Field>}</fieldset>
 <Button disabled={!valid||test.isPending||save.isPending} onClick={()=>test.mutate()}>测试连接</Button><Button disabled={!valid||save.isPending||test.isPending} onClick={()=>save.mutate()}>{save.isPending?'保存中…':'保存'}</Button><Button disabled={save.isPending} onClick={()=>dirty?setDiscard(true):onClose()}>取消</Button>{test.data?.draft_id===draftId&&<p role="status">{test.data.success?'草稿连接测试成功（尚未保存）：':'草稿连接测试失败：'}{test.data.message}</p>}{dirty&&!test.data&&!test.isPending&&<p>当前配置尚未完成连接测试，修改配置后旧测试结果失效。</p>}{test.isError&&<State kind="error" title={test.error.message}/>} {save.isError&&<State kind="error" title={save.error instanceof ApiError&&save.error.status===409?'配置版本冲突，请取消编辑并重新加载最新配置':save.error.message}/>} {(discard||blocker.state==='blocked')&&<Confirm title="模型配置尚未保存" busy={save.isPending} confirmLabel="放弃修改" onCancel={()=>{setDiscard(false);if(blocker.state==='blocked')blocker.reset();}} onConfirm={()=>{setDirty(false);if(blocker.state==='blocked')blocker.proceed();else onClose();}}>当前修改尚未保存，确定放弃？</Confirm>}</section>;
}
function SelectionForm({saved,models}:{saved:ModelSelection;models:ModelConfig[]}){
 const client=useQueryClient();const [draft,setDraft]=useState(saved);
 const save=useMutation({mutationFn:()=>settingsService.saveSelection(draft),onMutate:()=>captureDataEpoch(),onSuccess:(data,_vars,valid)=>{if(!valid?.())return;setDraft(data);client.setQueryData(['settings','selection'],data);void refreshModelBusiness(client);}});
 return <section><h3>默认模型</h3>{!models.some(m=>m.enabled&&m.id===saved.default_chat_model_id)&&<p role="status">尚未配置可用的默认问答模型。</p>}{!models.some(m=>m.enabled&&m.id===(saved.introduction_model_id??saved.default_chat_model_id))&&<p role="status">尚未配置可用的介绍生成模型，中文介绍无法生成。请选择介绍模型或配置默认问答模型后保存。</p>}<Field label="默认问答模型"><select disabled={save.isPending} value={draft.default_chat_model_id??''} onChange={e=>setDraft(d=>({...d,default_chat_model_id:e.target.value||null}))}><option value="">未配置</option>{models.filter(m=>m.enabled).map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></Field><Field label="介绍生成模型"><select disabled={save.isPending} value={draft.introduction_model_id??''} onChange={e=>setDraft(d=>({...d,introduction_model_id:e.target.value||null}))}><option value="">跟随默认模型</option>{models.filter(m=>m.enabled).map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></Field><Button disabled={save.isPending} onClick={()=>save.mutate()}>保存选择</Button>{save.isError&&<State kind="error" title={save.error instanceof ApiError&&save.error.status===409?'配置版本冲突，请取消编辑并重新加载最新配置':save.error.message}/>}</section>;
}
export default function ModelSettingsPage(){
 const client=useQueryClient();const [editing,setEditing]=useState<string|null>(null);const [deleting,setDeleting]=useState<ModelConfig|null>(null);const [replacement,setReplacement]=useState('');
 const models=useQuery({queryKey:['models'],queryFn:({signal})=>settingsService.models(signal)});
 const selection=useQuery({queryKey:['settings','selection'],queryFn:({signal})=>settingsService.selection(signal)});
 const detail=useQuery({queryKey:['settings','model',editing],enabled:!!editing&&editing!=='new',queryFn:({signal})=>settingsService.model(editing!,signal)});
 const remove=useMutation({mutationFn:(m:ModelConfig)=>settingsService.deleteModel(m.id,{revision:m.revision,replacement_default_id:selection.data?.default_chat_model_id===m.id?replacement||null:undefined,replacement_introduction_id:selection.data?.introduction_model_id===m.id?replacement||null:undefined}),onMutate:()=>captureDataEpoch(),onSuccess:(_data,_vars,valid)=>{if(!valid?.())return;setDeleting(null);void client.invalidateQueries({queryKey:['models']});void client.invalidateQueries({queryKey:['settings','selection']});}});
 if(models.isPending)return <State kind="loading" title="加载模型"/>;
 if(models.isError)return <State kind="error" title={models.error.message} retry={()=>void models.refetch()}/>;
 const alternatives=models.data.filter(m=>m.enabled&&m.id!==deleting?.id);
 const referenced=!!deleting&&(selection.data?.default_chat_model_id===deleting.id||selection.data?.introduction_model_id===deleting.id);
 return <><p>配置并保存可用的介绍生成模型后，系统将按后端调度规则处理中文介绍任务。所选模型会收到仓库名称、描述、语言、标签、许可证和 README 摘录。使用云端模型可能产生费用。</p>
 <Button disabled={editing!==null} onClick={()=>setEditing('new')}>添加模型</Button><div className="gw-model-list">
  {models.data.map(m => (
    <article
      className="gw-model-item"
      key={m.id}
    >
      <div className="gw-model-info">
        <div className="gw-model-heading">
          <strong>{m.name}</strong>

          <span
            className="gw-model-badge"
            data-enabled={m.enabled}
          >
            {m.enabled ? '已启用' : '已禁用'}
          </span>

          {m.in_use && (
            <span className="gw-model-badge">
              使用中
            </span>
          )}
        </div>

        <div className="gw-model-description">
          <span>
            {m.provider === 'ollama'
              ? 'Ollama'
              : m.provider === 'deepseek'
                ? 'DeepSeek'
                : m.provider}
          </span>

          <span>{m.model_name}</span>

          <span
            className="gw-model-connection"
            data-status={m.connection_status}
          >
            {connectionLabels[m.connection_status]
              ?? '未知连接状态'}
          </span>
        </div>
      </div>

      <div className="gw-model-actions">
        <Button
          disabled={editing !== null || m.in_use}
          onClick={() => setEditing(m.id)}
        >
          编辑
        </Button>

        <Button
          disabled={
            m.in_use ||
            !selection.isSuccess ||
            remove.isPending
          }
          onClick={() => {
            setDeleting(m);
            setReplacement('');
          }}
        >
          删除
        </Button>
      </div>
    </article>
  ))}
</div>
 {editing==='new'?<ModelForm key="new" onClose={()=>setEditing(null)}/>:editing&&(detail.isPending?<State kind="loading" title="加载模型详情"/>:detail.isError?<State kind="error" title={detail.error.message} retry={()=>void detail.refetch()}/>:<ModelForm key={detail.data.id} model={detail.data} onClose={()=>setEditing(null)}/>)}
 {selection.isSuccess?<SelectionForm key={selection.data.revision} saved={selection.data} models={models.data}/>:selection.isError?<State kind="error" title={selection.error.message} retry={()=>void selection.refetch()}/>:<State kind="loading" title="加载默认模型"/>}
 {deleting&&<Confirm title="删除模型" busy={remove.isPending} onCancel={()=>setDeleting(null)} onConfirm={()=>{if(!referenced||!alternatives.length||replacement)remove.mutate(deleting);}}>删除 {deleting.name}，历史消息保留。{referenced&&alternatives.length>0&&<Field label="替代模型（必选）"><select value={replacement} onChange={e=>setReplacement(e.target.value)}><option value="">请选择</option>{alternatives.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select></Field>}{remove.isError&&<p role="alert">{remove.error.message}</p>}</Confirm>}</>;
}
