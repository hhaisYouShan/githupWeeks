import {Link,Routes,Route} from 'react-router-dom';
import {usePreferences} from '../stores/preferences';
import {Button,State} from '../shared/WeeklyUI';
import RepositoryList from '../features/weekly/RepositoryList';
import WeeklyDemo from '../WeeklyDemo';
import '../weekly-demo.css';
export default function App(){const {theme,sidebar,toggleSidebar}=usePreferences();return <div className="gw-demo" data-theme={theme}><header><strong>GitHub Weekly</strong><nav><Link to="/">每周榜单</Link><Link to="/favorites">我的收藏</Link><Link to="/search">全局搜索</Link><Link to="/legacy-demo">其他页面（初版）</Link></nav><small>Mock Demo</small></header><div className="gw-shell">{sidebar&&<aside><h3>历史归档</h3>{['2026-12-14','2026-12-07','2026-11-30'].map(d=><p key={d}><Link to={'/weekly/'+d}>{d}</Link></p>)}</aside>}<main><Button onClick={toggleSidebar}>切换侧栏</Button><Routes><Route path="/" element={<RepositoryList mode="weekly"/>}/><Route path="/weekly/:date" element={<RepositoryList mode="weekly"/>}/><Route path="/search" element={<RepositoryList mode="search"/>}/><Route path="/favorites" element={<RepositoryList mode="favorites"/>}/><Route path="/project/:owner/:repo" element={<State kind="empty" title="详情路由待迁移，请使用初版页面"/>}/><Route path="/legacy-demo" element={<WeeklyDemo/>}/><Route path="*" element={<><h1>404</h1><Link to="/">返回首页</Link></>}/></Routes></main></div></div>}
