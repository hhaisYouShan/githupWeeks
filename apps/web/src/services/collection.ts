import {request} from './http';
import type {CollectionOverview,TaskAccepted,BatchAccepted,Task,TaskType,TaskStatus,Page,TaskDetail,TaskEvent,CursorPage,RawData} from './contracts';
const task=(id:string)=>'/tasks/'+encodeURIComponent(id);
export const collectionService={
 overview:(signal?:AbortSignal)=>request<CollectionOverview>('/collection/overview',{signal}),
 run:(idempotency_key:string,replace_running_task_id?:string)=>request<TaskAccepted>('/collection/run',{method:'POST',body:{idempotency_key,replace_running_task_id}}),
 retryBatch:(kind:'metadata'|'introductions',idempotency_key:string)=>request<BatchAccepted>('/collection/'+kind+'/retry',{method:'POST',body:{idempotency_key}}),
 tasks:(page:number,task_type?:TaskType,status?:TaskStatus,signal?:AbortSignal)=>request<Page<Task>>('/tasks',{query:{page,task_type,status},signal}),
 detail:(id:string,signal?:AbortSignal)=>request<TaskDetail>(task(id),{signal}),
 events:(id:string,after_id?:number,signal?:AbortSignal)=>request<CursorPage<TaskEvent>>(task(id)+'/events',{query:{after_id},signal}),
 raw:(id:string,rawId:string,signal?:AbortSignal)=>request<RawData>(task(id)+'/raw/'+encodeURIComponent(rawId),{signal}),
 retry:(id:string,idempotency_key:string,replace_running_task_id?:string)=>request<TaskAccepted>(task(id)+'/retry',{method:'POST',body:{idempotency_key,replace_running_task_id}}),
};
