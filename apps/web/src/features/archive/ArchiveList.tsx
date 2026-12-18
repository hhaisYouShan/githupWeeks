import {useQuery} from '@tanstack/react-query';
import {Link} from 'react-router-dom';
import {weeklyService} from '../../services/weekly';
import {State} from '../../shared/WeeklyUI';

export default function ArchiveList({missed=false}:{missed?:boolean}){
  const result=useQuery({queryKey:['archive',missed],queryFn:({signal})=>missed?weeklyService.missed(signal):weeklyService.periods(signal)});
  if(result.isPending)return <State kind="loading" title="加载周期中"/>;
  if(result.isError)return <State kind="error" title={result.error.message} retry={()=>void result.refetch()}/>;
  if(!result.data.periods.length)return <State kind="empty" title={missed?'暂无漏采记录':'暂无历史归档'}/>;
  return <ul>{result.data.periods.map(period=><li key={period.id}>{missed?<span>{period.period_start_date} · 漏采</span>:<Link to={'/weekly/'+period.period_start_date}>{period.period_start_date} · {period.project_count??'—'}</Link>}</li>)}</ul>;
}
