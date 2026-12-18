import {request} from './http';
import type {GeneralSettings,GithubSettings,GithubUpdate,GithubTest,ConnectionResult,CollectionSettings,ModelConfig,ModelDraft,ModelSelection,ModelDelete,Deleted} from './contracts';
const model=(id:string)=>'/settings/models/'+encodeURIComponent(id);
export const settingsService={
 general:(signal?:AbortSignal)=>request<GeneralSettings>('/settings/general',{signal}),
 saveGeneral:(body:GeneralSettings)=>request<GeneralSettings>('/settings/general',{method:'PUT',body}),
 github:(signal?:AbortSignal)=>request<GithubSettings>('/settings/github',{signal}),
 saveGithub:(body:GithubUpdate)=>request<GithubSettings>('/settings/github',{method:'PUT',body}),
 testGithub:(body:GithubTest)=>request<ConnectionResult>('/settings/github/test',{method:'POST',body}),
 collection:(signal?:AbortSignal)=>request<CollectionSettings>('/settings/collection',{signal}),
 models:(signal?:AbortSignal)=>request<ModelConfig[]>('/settings/models',{signal}),
 model:(id:string,signal?:AbortSignal)=>request<ModelConfig>(model(id),{signal}),
 createModel:(body:ModelDraft)=>request<ModelConfig>('/settings/models',{method:'POST',body}),
 updateModel:(id:string,revision:number,draft:ModelDraft)=>request<ModelConfig>(model(id),{method:'PUT',body:{revision,draft}}),
 testModel:(draft:ModelDraft,draft_id:string,model_id?:string)=>request<ConnectionResult>('/settings/models/test',{method:'POST',body:{draft,draft_id,model_id}}),
 deleteModel:(id:string,body:ModelDelete)=>request<Deleted>(model(id),{method:'DELETE',body}),
 selection:(signal?:AbortSignal)=>request<ModelSelection>('/settings/models/selection',{signal}),
 saveSelection:(body:ModelSelection)=>request<ModelSelection>('/settings/models/selection',{method:'PUT',body}),
};
