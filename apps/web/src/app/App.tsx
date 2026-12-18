import {Link,Routes,Route} from 'react-router-dom';
import {usePreferences} from '../stores/preferences';
import {Button,State} from '../shared/WeeklyUI';
import RepositoryList from '../features/weekly/RepositoryList';
import ArchiveList from '../features/archive/ArchiveList';
import CollectionPage from '../features/collection/CollectionPage';
import TaskPage from '../features/collection/TaskPage';
import SettingsPage from '../features/settings/SettingsPage';
import ProjectPage from '../features/project/ProjectPage';
import '../weekly-demo.css';

export default function App(){
 const {theme,sidebar,toggleSidebar}=usePreferences();
 return <div className="gw-demo" data-theme={theme}><header><strong>GitHub Weekly</strong><nav><Link to="/">每周榜单</Link><Link to="/favorites">我的收藏</Link><Link to="/search">全局搜索</Link><Link to="/collection">采集管理</Link><Link to="/settings">系统设置</Link></nav></header><div className="gw-shell">{sidebar&&<aside><h3>历史归档</h3><ArchiveList/><Link to="/missing">漏采记录</Link></aside>}<main><Button onClick={toggleSidebar}>切换侧栏</Button><Routes><Route path="/" element={<RepositoryList mode="weekly"/>}/><Route path="/weekly/:date" element={<RepositoryList mode="weekly"/>}/><Route path="/search" element={<RepositoryList mode="search"/>}/><Route path="/favorites" element={<RepositoryList mode="favorites"/>}/><Route path="/project/:owner/:repo" element={<ProjectPage/>}/><Route path="/missing" element={<><h1>漏采记录</h1><ArchiveList missed/></>}/><Route path="/collection" element={<CollectionPage/>}/><Route path="/collection/:runId" element={<TaskPage/>}/><Route path="/settings" element={<SettingsPage/>}/><Route path="*" element={<><State kind="empty" title="404"/><Link to="/">返回首页</Link></>}/></Routes></main></div></div>;
}
