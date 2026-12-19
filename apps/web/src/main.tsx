import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import {createBrowserRouter,RouterProvider} from 'react-router-dom';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import App from './app/App';

const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
const router=createBrowserRouter([{path:'*',element:<App/>}]);
createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={client}><RouterProvider router={router}/></QueryClientProvider></StrictMode>);
