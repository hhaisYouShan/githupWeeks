function children(node: Node): string {
  return Array.from(node.childNodes, markdown).join('');
}

function markdown(node: Node): string {
  if (node.nodeType === 3) return (node.textContent ?? '').replace(/\s+/g, ' ');
  if (node.nodeType !== 1) return '';
  const el = node as HTMLElement;
  const tag = el.localName;
  const block = (s: string) => (s ? '\n\n' + s.trim() + '\n\n' : '');
  if (
    el.matches(
      'script,style,iframe,svg,button,form,template,noscript,[hidden],[aria-hidden="true"]',
    )
  )
    return '';
  if (el.matches('.katex-display,.katex,math')) {
    const tex = el.querySelector(
      'annotation[encoding="application/x-tex"]',
    )?.textContent;
    if (tex)
      return el.matches('.katex-display,[display="block"]')
        ? block('$$\n' + tex + '\n$$')
        : '$' + tex + '$';
  }
  if (tag === 'br') return '\n';
  if (tag === 'hr') return block('---');
  if (tag === 'pre' || tag === 'code') {
    const code = el.querySelector('code') ?? el;
    const text = code.textContent ?? '';
    const ticks = String.fromCharCode(96);
    const fence = ticks.repeat(
      Math.max(
        tag === 'pre' ? 3 : 1,
        ...Array.from(text.matchAll(/\x60+/g), (m) => m[0].length + 1),
      ),
    );
    const lang =
      code.className.match(/\blanguage-([\w+-]+)/)?.[1] ??
      el.className.match(/\blanguage-([\w+-]+)/)?.[1] ??
      el.getAttribute('data-language')?.match(/^[\w+-]+$/)?.[0] ??
      '';
    return tag === 'pre'
      ? block(fence + lang + '\n' + text.replace(/\n$/, '') + '\n' + fence)
      : fence + text + fence;
  }
  if (tag === 'table') {
    const rows = Array.from((el as HTMLTableElement).rows, (row) =>
      Array.from(row.cells, (cell) =>
        children(cell).trim().replace(/\n+/g, ' ').replaceAll('|', '\\|'),
      ),
    );
    const width = Math.max(0, ...rows.map((row) => row.length));
    if (!width) return '';
    rows.splice(1, 0, Array(width).fill('---'));
    return block(
      rows
        .map(
          (row) =>
            '| ' +
            row.concat(Array(width - row.length).fill('')).join(' | ') +
            ' |',
        )
        .join('\n'),
    );
  }
  if (tag === 'ul' || tag === 'ol') {
    return block(
      Array.from(el.children)
        .filter((li) => li.localName === 'li')
        .map((li, i) => {
          const prefix =
            tag === 'ul'
              ? '- '
              : Number(el.getAttribute('start') ?? 1) + i + '. ';
          return (
            prefix +
            children(li)
              .trim()
              .replace(/\n+/g, '\n' + ' '.repeat(prefix.length))
          );
        })
        .join('\n'),
    );
  }
  const value = children(el);
  const text = value.trim();
  if (!text) return value;
  if (/^h[1-6]$/.test(tag))
    return block('#'.repeat(Number(tag[1])) + ' ' + text);
  if (tag === 'blockquote') return block(text.replace(/^/gm, '> '));
  if (tag === 'a') {
    const href = el.getAttribute('href')?.trim();
    if (
      href &&
      /^(https?:\/\/|mailto:|#)/i.test(href) &&
      !/[<>\r\n]/.test(href)
    )
      return '[' + text + '](<' + href + '>)';
  }
  const mark =
    tag === 'strong' ||
    tag === 'b' ||
    /^(bold|[6-9]00)$/.test(el.style?.fontWeight)
      ? '**'
      : tag === 'em' || tag === 'i'
        ? '*'
        : tag === 'del' || tag === 's' || tag === 'strike'
          ? '~~'
          : '';
  const result =
    mark && !text.startsWith(mark)
      ? value.replace(text, () => mark + text + mark)
      : value;
  return /^(p|div|section|article)$/.test(tag) ? block(result) : result;
}

export function clipboardMarkdown(
  plain: string,
  html: string,
  source: string,
): string {
  if (source.trim()) return source;
  if (!html) return plain;
  // 只遍历离线模板。剪贴板节点不会挂入页面，也不会加载图片。
  const template = document.createElement('template');
  template.innerHTML = html;
  const root = template.content;
  root
    .querySelectorAll(
      'script,style,button,iframe,form,svg,template,noscript,[hidden],[data-testid="copy-turn-action-button"],[data-testid="copy-code-button"]',
    )
    .forEach((node) => node.remove());
  // 复制编辑器里的源码时，原始纯文本优先于语法着色生成的标签。
  if (
    plain &&
    root.textContent?.trim() === plain.trim() &&
    /^(?: {0,3}#{1,6} |\x60{3}|~~~)|\*\*[^\n]+?\*\*|\[[^\n]+?\]\(/m.test(plain)
  )
    return plain;
  if (
    plain &&
    !root.querySelector('h1,h2,h3,h4,h5,h6,table,pre,ul,ol,blockquote') &&
    root.textContent?.trim() &&
    plain.includes('**' + root.textContent.trim() + '**')
  )
    return plain;
  if (
    !template.content.querySelector(
      'strong,b,em,i,h1,h2,h3,h4,h5,h6,pre,code,a[href],table,ol,ul,blockquote,del,s,strike,hr,.katex,math,[style*="font-weight"]',
    )
  )
    return plain;
  // 代码编辑器可能将 Markdown 源码整段放入一个 pre。
  if (
    root.childElementCount === 1 &&
    root.firstElementChild?.localName === 'pre' &&
    /^ {0,3}(?:#{1,6} |\x60{3}|~~~)/m.test(plain)
  )
    return plain;
  return children(root).trim() || plain;
}
