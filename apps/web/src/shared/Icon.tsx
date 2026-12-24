const paths = {
  chat: 'M8 19H6a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3h-5l-5 3zM8 10h8m-8 4h5',
  menu: 'M3 6h18M3 12h18M3 18h18',
  board: 'M4 20v-8h4v8zm6 0V4h4v16zm6 0V9h4v11z',
  star: 'M12 3l3 6 6.6 1-4.8 4.7 1.1 6.4-5.9-3-5.9 3 1.1-6.4L2.4 10 9 9z',
  archive: 'M3 4h18v5H3zM5 9v11h14V9M10 13h4',
  calendar: 'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16m-10 4 4 4m0-4-4 4',
  sync: 'M20 10a8 8 0 0 0-14-3L4 9m0-5v5h5m-5 5a8 8 0 0 0 14 3l2-2m0 5v-5h-5',
  settings: 'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  theme: 'M21 12a9 9 0 1 1-9-9 7 7 0 0 0 9 9Z',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6',
  error: 'M12 3 2 21h20ZM12 10v4m0 3v.1',
  spark: 'M10 4Q10 12 2 13Q10 14 10 22Q11 14 18 13Q11 12 10 4ZM19 2v6m-3-3h6',
  brand: 'M2 18h20M4 14l5-5 4 4 4-6 3 4M6 21h12M5 5h5',
};
export function Icon({ name, size = 18 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
