// @vitest-environment jsdom
import { expect, it, vi } from 'vitest';
import { createRoot } from 'react-dom/client';
import NoteDiagram, { diagramImage, diagramPalette } from './NoteDiagram';
import { usePreferences } from '../../stores/preferences';

const svg =
  '<svg xmlns="http://www.w3.org/2000/svg" width="100%" style="max-width: 1200px" viewBox="-8 -8 1200 500"></svg>';
vi.mock('mermaid', () => ({
  default: { initialize: vi.fn(), render: async () => ({ svg }) },
}));

it('保留原图宽高比并取消 SVG 自身的宽度上限', () => {
  const image = diagramImage(svg);
  expect(image.width).toBe(1200);
  expect(decodeURIComponent(image.url)).toContain('height="500"');
  expect(decodeURIComponent(image.url)).not.toContain('max-width');
  expect(() => diagramImage('<svg/>')).toThrow();
});

it('切换主题并支持原始大小、适应宽度和放大', async () => {
  vi.stubGlobal('matchMedia', () => ({
    matches: false,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  const mermaid = (await import('mermaid')).default;
  const el = document.createElement('div');
  const root = createRoot(el);
  try {
    root.render(<NoteDiagram text="flowchart TB\n A-->B" />);
    await vi.waitFor(() => expect(el.querySelector('img')).toBeTruthy());
    usePreferences.getState().setTheme('dark');
    await vi.waitFor(() =>
      expect(mermaid.initialize).toHaveBeenLastCalledWith(
        expect.objectContaining({ themeVariables: diagramPalette(true) }),
      ),
    );
    const buttons = el.querySelectorAll('button');
    buttons[3].click();
    await vi.waitFor(() =>
      expect(el.querySelector('img')?.style.width).toBe('100%'),
    );
    buttons[1].click();
    await vi.waitFor(() =>
      expect(el.querySelector('img')?.style.width).toBe('1200px'),
    );
    buttons[2].click();
    await vi.waitFor(() =>
      expect(el.querySelector('img')?.style.width).toBe('1380px'),
    );
  } finally {
    root.unmount();
    usePreferences.getState().setTheme('system');
    vi.unstubAllGlobals();
  }
});
