// @vitest-environment jsdom
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it, vi } from 'vitest';
import ProjectNotes from './ProjectNotes';
import { notesService } from '../../services/notes';

it('跨页选择、目录、排序、阅读位置、沉浸和分屏编辑', async () => {
  const list = vi
    .spyOn(notesService, 'list')
    .mockImplementation(async (repository_id, page = 1) => ({
      total: 2,
      page,
      page_size: 1,
      total_pages: 2,
      items: [
        {
          repository_id,
          id: String(page),
          title: '文章' + page,
          content: '# 章节' + page + '\n\n```text\n# 示例\n```',
          revision: 0,
          created_at: 1000,
          updated_at: 1000,
        },
      ],
    }));
  const el = document.createElement('div');
  document.body.append(el);
  const root = createRoot(el);
  const client = new QueryClient();
  const buttons = () =>
    el.querySelectorAll<HTMLButtonElement>('.gw-index-item');
  function click(name: string) {
    const target = Array.from(el.querySelectorAll('button')).find(
      (b) => b.textContent === name,
    );
    expect(target).toBeTruthy();
    target!.click();
  }
  try {
    root.render(
      <QueryClientProvider client={client}>
        <ProjectNotes repositoryId="test" />
      </QueryClientProvider>,
    );
    await vi.waitFor(() => expect(buttons()).toHaveLength(2));
    expect(el.querySelector('textarea')).toBeNull();
    expect(el.querySelectorAll('.gw-reader')).toHaveLength(1);
    const article = el.querySelector('article')!;
    click('隐藏备注目录');
    await vi.waitFor(() =>
      expect(el.querySelector<HTMLElement>('#note-index')?.hidden).toBe(true),
    );
    click('隐藏本文目录');
    await vi.waitFor(() =>
      expect(el.querySelector<HTMLElement>('#note-outline')?.hidden).toBe(true),
    );
    expect(el.querySelector('article')).toBe(article);
    click('显示备注目录');
    await vi.waitFor(() =>
      expect(el.querySelector<HTMLElement>('#note-index')?.hidden).toBe(false),
    );
    click('显示本文目录');
    await vi.waitFor(() =>
      expect(el.querySelector<HTMLElement>('#note-outline')?.hidden).toBe(
        false,
      ),
    );
    article.scrollTop = 123;
    buttons()[1].click();
    await vi.waitFor(() =>
      expect(el.querySelector('.gw-outline-item')?.textContent).toBe('章节2'),
    );
    expect(el.querySelectorAll('.gw-outline-item')).toHaveLength(1);
    expect(buttons()[0].hasAttribute('aria-current')).toBe(false);
    expect(buttons()[1].getAttribute('aria-current')).toBe('page');
    buttons()[1].dispatchEvent(
      new KeyboardEvent('keydown', {
        key: 'ArrowUp',
        altKey: true,
        bubbles: true,
      }),
    );
    await vi.waitFor(() => expect(buttons()[0].textContent).toContain('文章2'));
    expect(JSON.parse(localStorage.getItem('ghw:notes:test:order')!)).toEqual([
      '2',
      '1',
    ]);
    buttons()[1].click();
    await vi.waitFor(() =>
      expect(el.querySelector('article')?.scrollTop).toBe(123),
    );
    const data = new Map<string, string>();
    const transfer = {
      setData: (key: string, value: string) => data.set(key, value),
      getData: (key: string) => data.get(key),
      get types() {
        return Array.from(data.keys());
      },
    };
    for (const [name, index] of [
      ['dragstart', 0],
      ['dragover', 1],
      ['drop', 1],
    ] as const) {
      const event = Object.assign(
        new Event(name, { bubbles: true, cancelable: true }),
        { dataTransfer: transfer },
      );
      buttons()[index].dispatchEvent(event);
    }
    await vi.waitFor(() => expect(buttons()[0].textContent).toContain('文章1'));
    click('沉浸模式');
    await vi.waitFor(() =>
      expect(el.querySelector('.is-immersive')).toBeTruthy(),
    );
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await vi.waitFor(() =>
      expect(el.querySelector('.is-immersive')).toBeNull(),
    );
    click('编辑');
    await vi.waitFor(() =>
      expect(el.querySelector('textarea')?.value).toContain('# 章节1'),
    );
    expect(el.querySelector('.gw-note-split h1')?.textContent).toBe('章节1');
    click('取消');
    await vi.waitFor(() => expect(el.querySelector('textarea')).toBeNull());
    click('＋ 新建备注');
    await vi.waitFor(() =>
      expect(el.querySelector('textarea')?.value).toBe(''),
    );
  } finally {
    root.unmount();
    client.clear();
    el.remove();
    list.mockRestore();
    localStorage.clear();
  }
});
