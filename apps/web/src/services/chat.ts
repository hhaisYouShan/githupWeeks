import {request,captureDataEpoch} from './http';
import type {Session,Page,CursorPage,Message,Generation,ModelConfig,Deleted,EventData} from './contracts';
const session=(id:string)=>'/sessions/'+encodeURIComponent(id);
const generation=(id:string)=>'/generations/'+encodeURIComponent(id);
const sessions=(id:string)=>'/repositories/'+encodeURIComponent(id)+'/sessions';
export const chatService={
 sessions:(id:string,page:number,signal?:AbortSignal)=>request<Page<Session>>(sessions(id),{query:{page},signal}),
 create:(id:string)=>request<Session>(sessions(id),{method:'POST',body:{}}),
 session:(id:string,signal?:AbortSignal)=>request<Session>(session(id),{signal}),
 model:(id:string,model_id:string)=>request<Session>(session(id)+'/model',{method:'PUT',body:{model_id}}),
 delete:(id:string)=>request<Deleted>(session(id),{method:'DELETE'}),
 messages:(id:string,before_sequence?:number,signal?:AbortSignal)=>request<CursorPage<Message>>(session(id)+'/messages',{query:{before_sequence},signal}),
 send:(id:string,content:string,idempotency_key:string)=>request<Generation>(session(id)+'/messages',{method:'POST',body:{content,idempotency_key}}),
 regenerate:(id:string,messageId:string,idempotency_key:string)=>request<Generation>(session(id)+'/messages/'+encodeURIComponent(messageId)+'/regenerate',{method:'POST',body:{idempotency_key}}),
 generation:(id:string,signal?:AbortSignal)=>request<Generation>(generation(id),{signal}),
 stop:(id:string)=>request<Generation>(generation(id)+'/stop',{method:'POST'}),
 models:(signal?:AbortSignal)=>request<ModelConfig[]>('/settings/models',{signal}),
};
export function subscribeGeneration(id:string,onEvent:(kind:string,data:EventData)=>void,onError:()=>void){
 const validEpoch=captureDataEpoch();
 const source=new EventSource('/api/v1'+generation(id)+'/events');
 let closed=false;
 const close=()=>{if(closed)return;closed=true;source.onerror=null;source.close();};
 for(const kind of ['snapshot','delta','status','terminal','reset','heartbeat']){
  source.addEventListener(kind,(event:MessageEvent<string>)=>{
   if(closed)return;
   if(!validEpoch()){close();return;}
   try{
    const data:EventData=JSON.parse(event.data);
    if(!validEpoch(data.data_epoch)){close();return;}
    if(data.generation_id!==null && data.generation_id!==id)return;
    if(kind==='terminal'||(kind==='reset'&&data.status==='deleted'))close();
    onEvent(kind,data);
   }catch{onError();}
  });
 }
 source.onerror=()=>{if(!validEpoch()){close();return;}if(!closed)onError();};
 return close;
}
