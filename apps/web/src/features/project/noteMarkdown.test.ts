import { expect, it } from 'vitest';
import { noteMarkdown } from './noteMarkdown';

it('识别复制的章节、列表后的正文和制表符表格', () => {
  const result = noteMarkdown(
    '一、定位\n1.1 简介\n- 第一项\n正文\n名称\t用途\nA\tB',
  );
  expect(result).toContain('## 一、定位');
  expect(result).toContain('### 1.1 简介');
  expect(result).toContain('- 第一项\n\n正文');
  expect(result).toContain('| 名称 | 用途 |\n| --- | --- |\n| A | B |');
});

it('保留结构图缩进和后续段落', () => {
  expect(noteMarkdown('项目/\n├── src/\n└── docs/\n说明')).toContain(
    '~~~text\n项目/\n├── src/\n└── docs/\n~~~\n\n说明',
  );
});

it('保留现有 Markdown 代码块及其中的制表符', () => {
  const source = '~~~text\n一、内容\nA\tB\nC\tD\n~~~';
  expect(noteMarkdown(source)).toBe(source);
});

it('提示词标题和围栏不影响其他章节、结构图及表格', () => {
  const code = '~~~text\n二、保留原文\nA\tB\nC\tD\n~~~';
  const text =
    '一、产品功能地图\n1.1 整体功能地图\n项目\n├── 管理\n└── 配置\n# 角色\n' +
    code +
    '\n名称\t用途\nA\tB';
  const result = noteMarkdown(text);
  expect(result).toContain('## 一、产品功能地图');
  expect(result).toContain('### 1.1 整体功能地图');
  expect(result).toContain('~~~text\n项目\n├── 管理\n└── 配置\n~~~');
  expect(result).toContain('# 角色\n' + code);
  expect(result).toContain('| 名称 | 用途 |');
});
