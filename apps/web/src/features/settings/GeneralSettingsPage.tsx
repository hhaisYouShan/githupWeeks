import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {usePreferences} from '../../stores/preferences';
import {ApiError,captureDataEpoch} from '../../services/http';
import {settingsService} from '../../services/settings';
import {Button,State} from '../../shared/WeeklyUI';
import type {GeneralSettings} from '../../services/contracts';
export default function GeneralSettingsPage(){
 const client=useQueryClient();const setTheme=usePreferences(s=>s.setTheme);
 const query=useQuery({queryKey:['settings','general'],queryFn:({signal})=>settingsService.general(signal)});
 const save=useMutation({
  mutationFn:settingsService.saveGeneral,
  onMutate:()=>captureDataEpoch(),
  onSuccess:(data,_variables,valid)=>{if(!valid?.())return;client.setQueryData(['settings','general'],data);setTheme(data.theme);},
  onError:(error,_variables,valid)=>{if(!valid?.())return;if(query.data)setTheme(query.data.theme);if(error instanceof ApiError&&error.status===409)void client.invalidateQueries({queryKey:['settings','general']});},
 });
 if(query.isPending)return <State kind="loading" title="加载常规设置"/>;
 if(query.isError)return <State kind="error" title={query.error.message} retry={()=>void query.refetch()}/>;
 return <section><h2>主题</h2>{(['system','light','dark'] as GeneralSettings['theme'][]).map(theme=><Button key={theme} disabled={save.isPending} aria-pressed={query.data.theme===theme} onClick={()=>{setTheme(theme);save.mutate({...query.data,theme});}}>{({system:'跟随系统',light:'浅色',dark:'深色'})[theme]}</Button>)}{save.isError&&<State kind="error" title={save.error instanceof ApiError && save.error.status===409?'设置已被其他操作更新，请核对最新设置后重新保存':save.error.message}/>}</section>;
}
