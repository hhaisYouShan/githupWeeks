import type { Entry } from './weeklyData';

const paths = {
  sidebar: 'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM9 3v18',
  warning: 'M10.3 4a2 2 0 0 1 3.4 0L22 18a2 2 0 0 1-1.7 3H3.7A2 2 0 0 1 2 18ZM12 9v4m0 3.5v.2',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1Zm0 0v14',
  back: 'M21 12H3m7-7-7 7 7 7',
  trend: 'M3 17l6-6 4 4 8-9m-7 0h7v7',
  bookmark: 'M6 3h12a1 1 0 0 1 1 1v17l-7-4.8L5 21V4a1 1 0 0 1 1-1Z',
  history: 'M3 5v5h5M3.5 10a9 9 0 1 1 1.4 7M12 7v5l3 2',
  settings: 'M10 2h4l.7 2.4 2 .9L19 4.2l2.8 4.6-2 1.9v2.6l2 1.9-2.8 4.6-2.3-1.1-2 .9L14 22h-4l-.7-2.4-2-.9L5 19.8l-2.8-4.6 2-1.9v-2.6l-2-1.9L5 4.2l2.3 1.1 2-.9L10 2Zm5.5 10a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Z',
  sun: 'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z',
  moon: 'M21 13.4A9 9 0 1 1 10.6 3 7.2 7.2 0 0 0 21 13.4Z',
  search: 'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM16 16l5 5',
  close: 'M6 6l12 12M6 18 18 6',
  prev: 'm15 6-6 6 6 6',
  next: 'm9 6 6 6-6 6',
  down: 'm6 9 6 6 6-6',
  calendar: 'M6 5h12q3 0 3 3v10q0 3-3 3H6q-3 0-3-3V8q0-3 3-3ZM8 3v4m8-4v4M3 10h18M7 14h2m3 0h1m3 0h1M7 17h2m3 0h1',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  sort: 'M8 6h13M8 11h9m-9 5h6M4 4v16m-3-3 3 3 3-3',
  star: 'm12 2.5 3 6.2 6.8 1-4.9 4.8 1.2 6.8-6.1-3.2-6.1 3.2 1.2-6.8-4.9-4.8 6.8-1Z',
  fork: 'M8.5 5.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm12 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm-6 13a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0ZM6 8v1q0 3 3 3h6q3 0 3-3V8m-6 4v4',
  link: 'M14 3h7v7m0-7L10 14m0-9H6q-3 0-3 3v10q0 3 3 3h10q3 0 3-3v-4',
  ai: 'M10 5c1.2 6.2 2.8 7.8 9 9-6.2 1.2-7.8 2.8-9 9-1.2-6.2-2.8-7.8-9-9 6.2-1.2 7.8-2.8 9-9Zm8-4v7m-3.5-3.5h7',
  up: 'M12 20V4m-7 7 7-7 7 7',
  expand: 'M15 3h6v6M9 21H3v-6m0 6 7-7m4-4 7-7',
  shrink: 'M14 4v6h6M10 20v-6H4m6 0-7 7m11-11 7-7',
};

export function Icon({ name, size = 18, filled = false }: {
  name: keyof typeof paths; size?: number; filled?: boolean;
}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" stroke="currentColor"
    fill={filled ? 'currentColor' : 'none'} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round">
    <path d={paths[name]} />
  </svg>;
}

// Local demo artwork keeps the list independent of remote avatar services.
const logos: Record<string, [string, React.ReactNode]> = {
  anthropics: ['#dc7756', <path fill="#fffaf0" d="m6 37-1-4 19-3-17-6 2-4 17 6-10-14 4-2 10 14-1-19 5 1-1 18 9-16 4 3-9 15 16-10 2 4-16 10 19-2 1 5-20 1 18 7-2 4-17-7 11 15-4 2-10-15 1 19-5 1-1-20-9 17-4-2 10-18-16 12-3-4 17-11Z"/>],
  'browser-use': ['#1b1b1d', <g fill="#fff">
    <path d="M12 12h8v6h6v6h12v-6h6v-6h8v16h4v16h-5v6H13v-6H8V28h4Z"/>
    <path fill="#151515" d="M16 30h11v10H16zm21 0h11v10H37z"/>
    <path fill="#ff792c" d="M23 44h18v4H23z"/>
  </g>],
  'public-apis': ['#3479f6', <g fill="none" stroke="white" strokeLinecap="round" strokeLinejoin="round" strokeWidth="4.5">
    <path d="m21 21-11 11 11 11m22-22 11 11-11 11m-6-29L27 50"/>
  </g>],
  ollama: ['white', <g fill="none" stroke="#171717" strokeWidth="2.8">
    <path d="M16 38c-6-5-2-11 3-13C10-1 25 2 27 21q5-2 10 0C39 2 54-1 45 25c5 2 9 8 3 13 6 14-7 18-16 18S10 52 16 38Z"/>
    <ellipse cx="32" cy="44" rx="10" ry="8"/>
    <path d="M29 41h6l-3 2zM32 43v4m-4-1q4 3 8 0M22 34v-3m20 3v-3"/>
  </g>],
  supabase: ['#171c1b', <path fill="#45cf96" d="M34 7v21h20L30 58V36H10Z"/>],
  alibaba: ['#ff681c', <path fill="none" stroke="white" strokeWidth="5" d="M25 17H12v30h13m14 0h13V17H39M23 32h18"/>],
  rustdesk: ['#1676f9', <path d="M9 15h46v31H9zm12 39h22m-11-8v8M22 28h20l-5-5m5 12H22l5 5" fill="none" stroke="white" strokeWidth="3"/>],
  vitejs: ['#f5f3ff', <><path fill="#9254f9" d="m5 12 27 47 27-47-27 6Z"/><path fill="#ffcd10" d="m25 9 20-4-8 18 7-2-17 30 3-19-9 2Z"/></>],
  'n8n-io': ['#fff0f2', <g fill="none" stroke="#ee4765" strokeWidth="3.5"><path d="M14 39h7m11 0h6l7-15h5M32 39h14"/>{[[10,39],[26,39],[51,24],[51,39]].map(([x,y]) => <circle key={x+y} cx={x} cy={y} r="5"/>)}</g>],
  microsoft: ['white', <><path fill="#f25022" d="M12 12h19v19H12Z"/><path fill="#7fba00" d="M33 12h19v19H33Z"/><path fill="#00a4ef" d="M12 33h19v19H12Z"/><path fill="#ffb900" d="M33 33h19v19H33Z"/></>],
  vercel: ['#101010', <path fill="white" d="m32 12 24 40H8Z"/>],
  langgenius: ['#265df9', 'D'],
  'astral-sh': ['#332453', 'uv'],
  grafana: ['#ff882b', 'G'],
  localsend: ['#168981', <path fill="none" stroke="white" strokeWidth="4" d="M25 14H12v36h13m14 0h13V14H39M20 32h24l-8-8m0 16 8-8"/>],
  'open-webui': ['#141414', 'OW'],
};

export function Logo({ owner }: { owner: string }) {
  const [color, mark] = Object.prototype.hasOwnProperty.call(logos, owner) ? logos[owner] : ['#68717f', owner.slice(0, 2).toUpperCase() || '?'];
  return <span aria-hidden="true" className="logo" style={{ backgroundColor: color }}>
    {typeof mark === 'string' ? mark : <svg viewBox="0 0 64 64">{mark}</svg>}
  </span>;
}

const languages: Record<string, string> = {
  TypeScript: '#3178c6', Python: '#3776ab', Shell: '#87c651', Go: '#00abc2',
  JavaScript: '#edc824', Rust: '#c5774a', Dart: '#00b4ab',
};
const number = (n: number) => n.toLocaleString('en-US');

export function Metrics({ project }: { project: Entry }) {
  return <div className="metrics">
    <span><i style={{ background: languages[project.language] || '#949ca9' }}/>{project.language}</span>
    <span title="Stars"><Icon name="star" size={16}/>{number(project.stars)}</span>
    <span title="Forks"><Icon name="fork" size={16}/>{number(project.forks)}</span>
    <span className="gain"><Icon name="trend" size={17}/>+{number(project.gain)} <span>本周新增</span></span>
  </div>;
}
