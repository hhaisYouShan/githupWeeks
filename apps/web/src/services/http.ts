import type {Envelope} from './contracts';
export class ApiError extends Error {
  constructor(public readonly status:number, public readonly payload:unknown) {
    super(status===501?'后端业务尚未实现': '请求失败（'+status+'）');
  }
}
export async function request<T>(path:string, options:{query?:Record<string,string|number|undefined>;method?:'GET'|'PUT'|'DELETE'|'POST';signal?:AbortSignal;body?:unknown}={}):Promise<T>{
  const query=new URLSearchParams();
  for(const [key,value] of Object.entries(options.query??{})) if(value!==undefined) query.set(key,String(value));
  const response=await fetch('/api/v1'+path+(query.size?'?'+query:''),{method:options.method??'GET',signal:options.signal,headers:options.body===undefined?undefined:{'Content-Type':'application/json'},body:options.body===undefined?undefined:JSON.stringify(options.body)});
  if(!response.ok) throw new ApiError(response.status,await response.json().catch(()=>null));
  const envelope:Envelope<T>=await response.json();
  return envelope.data;
}
