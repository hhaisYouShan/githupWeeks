// @vitest-environment jsdom
import { expect, it, vi } from 'vitest';
import { createRoot } from 'react-dom/client';
import NoteBody from './NoteBody';
import { clipboardMarkdown } from './notePaste';

it('粘贴到预览保留重点、嵌套列表、链接和示例中的 Markdown 标题', async () => {
  const text = clipboardMarkdown(
    '一、项目\n重点\n# 角色',
    '<h2>一、项目</h2><p><strong>重点</strong></p><ol><li>父项<ul><li>子项</li></ul></li></ol>' +
      '<a href="https://example.org/">来源</a><pre><code># 角色</code></pre><img src="https://example.org/track">',
    '',
  );
  const el = document.createElement('div');
  const root = createRoot(el);
  try {
    root.render(<NoteBody text={text} />);
    await vi.waitFor(() =>
      expect(el.querySelector('strong')?.textContent).toBe('重点'),
    );
    expect(el.querySelector('ol ul li')?.textContent).toBe('子项');
    expect(el.querySelector('a')?.href).toBe('https://example.org/');
    expect(el.querySelector('pre')?.textContent).toContain('# 角色');
    expect(el.querySelector('img')).toBeNull();
  } finally {
    root.unmount();
  }
});

it('数学公式和代码高亮相互独立', async () => {
  const el = document.createElement('div');
  const root = createRoot(el);
  try {
    root.render(
      <NoteBody
        text={'公式 $x^2$ 和 `$y$`\n\n```js\nconst price = "$100$";\n```'}
      />,
    );
    await vi.waitFor(
      () => {
        expect(el.querySelectorAll('.katex')).toHaveLength(1);
        expect(el.querySelector('.hljs-keyword')?.textContent).toBe('const');
      },
      { timeout: 4000 },
    );
    expect(el.querySelector('pre')?.textContent).toContain('$100$');
    expect(el.querySelector('p code')?.textContent).toBe('$y$');
  } finally {
    root.unmount();
  }
});
