import {request} from './http';
import type {Weekly,Archive,Page,SearchItem,Repository,FavoriteState,Detail,History,TaskAccepted} from './contracts';

export interface WeeklyFilters {
 appearance?: 'all' | 'first' | 'continuous' | 'again';
 language?: string;
 sort?: 'rank' | 'stars_period' | 'stars_total' | 'forks_total';
}

export const weeklyService={
 weekly:(date?:string,signal?:AbortSignal,filters:WeeklyFilters={})=>request<Weekly>('/weekly',{query:{period_date:date,...filters},signal}),
 periods:(signal?:AbortSignal)=>request<Archive>('/periods',{signal}),
 missed:(signal?:AbortSignal)=>request<Archive>('/periods/missed',{signal}),
 search:(q:string,page:number,signal?:AbortSignal)=>request<Page<SearchItem>>('/search',{query:{q,page},signal}),
 favorites:(page:number,signal?:AbortSignal)=>request<Page<Repository>>('/favorites',{query:{page},signal}),
 favorite:(id:string,enabled:boolean)=>request<FavoriteState>('/repositories/'+encodeURIComponent(id)+'/favorite',{method:enabled?'PUT':'DELETE'}),
 resolve:(owner:string,name:string,signal?:AbortSignal,period_date?:string)=>request<Detail>('/repositories/resolve',{query:{owner,name,period_date},signal}),
 history:(id:string,signal?:AbortSignal)=>request<History>('/repositories/'+encodeURIComponent(id)+'/history',{signal}),
 refreshReadme:(id:string)=>request<TaskAccepted>('/repositories/'+encodeURIComponent(id)+'/readme/refresh',{method:'POST',body:{idempotency_key:crypto.randomUUID()}}),
 regenerateIntroduction:(id:string)=>request<TaskAccepted>('/repositories/'+encodeURIComponent(id)+'/introduction/regenerate',{method:'POST',body:{idempotency_key:crypto.randomUUID()}}),
};
