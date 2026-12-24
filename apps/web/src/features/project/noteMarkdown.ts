// 仅在展示时处理从渲染页面复制的纯文本，不改写编辑器或持久化内容。
export function noteMarkdown(source: string): string {
  const lines = source.split(/\r?\n/);
  const result: string[] = [];
  const heading = /^[一二三四五六七八九十百]+、/;
  const subheading = /^\d+(?:\.\d+)+\s+\S/;
  const connector = /^\s*[│├└┌┬┼▼↓]/;
  const diagram = /[│├└┌┬┼▼↓]/;

  const fenceStart = /^ {0,3}(`{3,}|~{3,})/;
  const atx = /^ {0,3}#{1,6}(?:\s|$)/;
  let closing: RegExp | undefined;
  for (let i = 0; i < lines.length;) {
    const line = lines[i++];
    if (closing) {
      result.push(line);
      if (closing.test(line)) closing = undefined;
      continue;
    }
    const fence = line.match(fenceStart)?.[1];
    if (fence) {
      closing = new RegExp(
        '^ {0,3}' + fence[0] + '{' + fence.length + ',}[ \\t]*$',
      );
      result.push(line);
      continue;
    }
    if (atx.test(line) || /^\s*\|/.test(line)) {
      result.push(line);
      continue;
    }
    if (line.length <= 100 && (heading.test(line) || subheading.test(line))) {
      result.push('', (heading.test(line) ? '## ' : '### ') + line, '');
      continue;
    }
    if (line.includes('\t') && !/^\s/.test(line)) {
      const rows = [line];
      while (
        i < lines.length &&
        lines[i].includes('\t') &&
        !fenceStart.test(lines[i]) &&
        !atx.test(lines[i])
      )
        rows.push(lines[i++]);
      const width = line.split('\t').length;
      if (
        rows.length > 1 &&
        rows.every((row) => row.split('\t').length === width)
      ) {
        const table = rows.map(
          (row) =>
            '| ' + row.replaceAll('|', '\\|').replaceAll('\t', ' | ') + ' |',
        );
        result.push(
          '',
          table[0],
          '|' + ' --- |'.repeat(width),
          ...table.slice(1),
          '',
        );
      } else result.push(...rows);
      continue;
    }
    if (
      line.trim() &&
      (connector.test(line) || connector.test(lines[i] ?? ''))
    ) {
      const block = [line];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !lines[i].includes('\t') &&
        !fenceStart.test(lines[i]) &&
        !atx.test(lines[i]) &&
        !heading.test(lines[i]) &&
        !subheading.test(lines[i]) &&
        (diagram.test(lines[i]) ||
          /^ +/.test(lines[i]) ||
          connector.test(lines[i + 1] ?? '') ||
          /^\s*[↓▼]/.test(lines[i - 1]))
      ) {
        block.push(lines[i++]);
      }
      result.push('', '~~~text', ...block, '~~~', '');
      continue;
    }
    // 粘贴的无序列表后常缺空行，避免后续正文被归入最后一项。
    if (/^[-*+]\s/.test(lines[i - 2] ?? '') && /^[^\s*+-]/.test(line))
      result.push('');
    result.push(line);
  }
  return result.join('\n');
}
