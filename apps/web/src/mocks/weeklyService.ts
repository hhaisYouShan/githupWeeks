export interface Repo {id:string;owner:string;name:string;aliases:string[];description:string;language:string;stars:number|null;rank:number;available:boolean}
export type Scenario='success'|'error'|'slow'|'empty';
const seed:Repo[]=[{id:'mock-1',owner:'demo',name:'agent-workbench',aliases:['agent-kit'],description:'Agent workflow toolkit',language:'TypeScript',stars:1200,rank:1,available:true},{id:'mock-2',owner:'demo',name:'retrieval-lab',aliases:[],description:'Retrieval experiments',language:'Python',stars:800,rank:2,available:true},{id:'mock-3',owner:'demo',name:'archive',aliases:[],description:'Archived repository',language:'Unknown',stars:null,rank:3,available:false}];
export function createWeeklyMock(){
let scenario:Scenario='success';const favorites=new Map<string,number>();let settings={theme:'system',model:'',tokenConfigured:false};const sessions=new Map<string,{id:string;repoId:string;messages:string[]}>();
async function wait(signal?:AbortSignal){await new Promise<void>((resolve,reject)=>{if(signal?.aborted){reject(new DOMException('Aborted','AbortError'));return}const abort=()=>{clearTimeout(timer);reject(new DOMException('Aborted','AbortError'))};const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);resolve()},scenario==='slow'?1500:100);signal?.addEventListener('abort',abort,{once:true})});if(scenario==='error')throw new Error('模拟请求失败')}
const rows=()=>scenario==='empty'?[]:structuredClone(seed);
function page<T>(items:T[],requested=1,size=20){const current=Math.min(Math.max(1,requested),Math.max(1,Math.ceil(items.length/size)));return {items:items.slice((current-1)*size,current*size),total:items.length,page:current}}
return {
setScenario(value:Scenario){scenario=value},
async weekly(date='2026-12-14',signal?:AbortSignal){await wait(signal);return {date,status:'success' as const,items:rows()}},
async search(query:string,p=1,signal?:AbortSignal){await wait(signal);const q=query.trim().toLowerCase();return page(q?rows().filter(r=>[r.owner,r.name,r.description,r.language,...r.aliases].some(s=>s.toLowerCase().includes(q))):[],p)},
async favorite(id:string,enabled:boolean){await wait();if(!seed.some(r=>r.id===id))throw new Error('项目不存在');if(enabled)favorites.set(id,Date.now());else favorites.delete(id);return enabled},
async favorites(p=1,signal?:AbortSignal){await wait(signal);return page(rows().filter(r=>favorites.has(r.id)).sort((a,b)=>(favorites.get(b.id)??0)-(favorites.get(a.id)??0)||a.id.localeCompare(b.id)),p)},
async detail(id:string,signal?:AbortSignal){await wait(signal);return rows().find(r=>r.id===id)??null},
async readme(id:string,signal?:AbortSignal){await wait(signal);return {id,markdown:scenario==='empty'?'':'# Mock README\n\n仅用于静态 Demo。',version:'mock-v1'}},
async collection(signal?:AbortSignal){await wait(signal);return scenario==='empty'?[]:[{id:'mock-run-1',date:'2026-12-14',status:'success',logs:['模拟采集完成']}]},
async getSettings(){await wait();return {...settings}},
async saveSettings(draft:typeof settings){await wait();settings={...draft};return {...settings}},
async testModel(model:string){await wait();return {success:!!model.trim(),mock:true}},
async createSession(repoId:string){await wait();const id=crypto.randomUUID();sessions.set(id,{id,repoId,messages:[]});return id},
async sessions(repoId:string){await wait();return structuredClone([...sessions.values()].filter(s=>s.repoId===repoId))},
async *chat(id:string,prompt:string,signal?:AbortSignal){const session=sessions.get(id);if(!session)throw new Error('会话不存在');await wait(signal);session.messages.push(prompt);let answer='';try{for(const chunk of ['这是','模拟 AI ','回答。']){await wait(signal);answer+=chunk;yield chunk}}finally{if(answer)session.messages.push(answer)}},
async backupPreview(){await wait();return {mock:true,version:1,projects:seed.length,favorites:favorites.size,sessions:sessions.size}},
};
}
export const weeklyMock=createWeeklyMock();
