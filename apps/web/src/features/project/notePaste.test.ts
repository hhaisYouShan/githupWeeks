// @vitest-environment jsdom
import { expect, it } from 'vitest';
import { clipboardMarkdown } from './notePaste';

it('优先采用剪贴板的 Markdown 源码', () => {
  expect(clipboardMarkdown('重点', '<b>重点</b>', '**重点**')).toBe('**重点**');
});

it('已有 Markdown 不再添加加粗标记', () => {
  const text = '这是 **重点**。';
  expect(clipboardMarkdown(text, '<b>重点</b>', '')).toBe(text);
});

it('纯文本保留换行和制表符', () => {
  const text = '项目\t定位\nOrca\tAgent IDE';
  expect(clipboardMarkdown(text, '', '')).toBe(text);
});

it('ChatGPT 回答中的提示词标题不影响正文加粗、表格、引用和嵌套列表', () => {
  const html =
    '<article><h1>一、功能</h1><p>这是<strong>重点</strong>和<em>细节</em></p>' +
    '<pre><button>复制代码</button><code class="language-markdown"># 角色\n  内容</code></pre>' +
    '<blockquote>原文</blockquote><ol><li>父项<ul><li>子项</li></ul></li></ol>' +
    '<table><tr><th>功能</th><th>说明</th></tr><tr><td>项目</td><td>A|B</td></tr></table>' +
    '<a href="https://orca.dev/">来源</a><button>复制</button></article>';
  const result = clipboardMarkdown('一、功能\n这是重点\n# 角色', html, '');
  for (const fragment of [
    '# 一、功能',
    '**重点**',
    '*细节*',
    '```markdown\n# 角色\n  内容',
    '> 原文',
    '1. 父项\n   - 子项',
    '| 项目 | A\\|B |',
    '[来源](<https://orca.dev/>)',
  ]) {
    expect(result).toContain(fragment);
  }
  expect(result).not.toContain('复制');
});

it('复制公式只取 TeX，忽略重复排版和无关按钮', () => {
  const html =
    '<span class="katex"><math><annotation encoding="application/x-tex">x^2</annotation></math><span>x²</span></span>';
  expect(clipboardMarkdown('x²', html, '')).toBe('$x^2$');
});
