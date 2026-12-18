import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import WeeklyDemo from './WeeklyDemo';
createRoot(document.getElementById('root')!).render(<StrictMode><WeeklyDemo/></StrictMode>);
