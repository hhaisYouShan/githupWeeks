import {request} from './http';
import type {Weekly,Archive,Page,SearchItem,Repository,FavoriteState,Detail,History,Readme} from './contracts';
export const weeklyService={
 weekly:(date?:string,signal?:AbortSignal)=>request<Weekly>('/weekly',{query:{period_date:date},signal}),
 periods:(signal?:AbortSignal)=>request<Archive>('/periods',{signal}),
 missed:(signal?:AbortSignal)=>request<Archive>('/periods/missed',{signal}),
 search:(q:string,page:number,signal?:AbortSignal)=>request<Page<SearchItem>>('/search',{query:{q,page},signal}),
 favorites:(page:number,signal?:AbortSignal)=>request<Page<Repository>>('/favorites',{query:{page},signal}),
 favorite:(id:string,enabled:boolean)=>request<FavoriteState>('/repositories/'+encodeURIComponent(id)+'/favorite',{method:enabled?'PUT':'DELETE'}),
 resolve:(owner:string,name:string,signal?:AbortSignal,period_date?:string)=>request<Detail>('/repositories/resolve',{query:{owner,name,period_date},signal}),
 history:(id:string,signal?:AbortSignal)=>request<History>('/repositories/'+encodeURIComponent(id)+'/history',{signal}),
 readme:(id:string,signal?:AbortSignal)=>request<Readme>('/repositories/'+encodeURIComponent(id)+'/readme',{signal}),
};
