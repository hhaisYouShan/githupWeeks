import {create} from 'zustand';
type Theme='system'|'light'|'dark';
export const usePreferences=create<{theme:Theme;sidebar:boolean;setTheme:(theme:Theme)=>void;toggleSidebar:()=>void}>(set=>({theme:'system',sidebar:true,setTheme:theme=>set({theme}),toggleSidebar:()=>set(s=>({sidebar:!s.sidebar}))}));
