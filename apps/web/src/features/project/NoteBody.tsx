import NoteDiagram from './NoteDiagram';
import { memo, useEffect, useState } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { noteMarkdown } from './noteMarkdown';

function Formula({ tex, display }: { tex: string; display: boolean }) {
  const [html, setHtml] = useState('');
  useEffect(() => {
    let active = true;
    Promise.all([import('katex'), import('katex/dist/katex.min.css')])
      .then(([{ default: katex }]) => {
        if (active)
          setHtml(
            katex.renderToString(tex, {
              displayMode: display,
              trust: false,
              maxExpand: 500,
              maxSize: 12,
            }),
          );
      })
      .catch(() => {
        /* 无法解析时展示公式源码 */
      });
    return () => {
      active = false;
    };
  }, [tex, display]);
  return html ? (
    <span dangerouslySetInnerHTML={{ __html: html }} />
  ) : (
    <code>{tex}</code>
  );
}

function CodeBlock({ language, text }: { language: string; text: string }) {
  const [highlight, setHighlight] = useState('');

  useEffect(() => {
    let active = true;
    async function render() {
      if (!language || language === 'text' || text.length > 20000) return;
      if (language === 'mermaid') return;
      const { default: hljs } = await import('highlight.js/lib/common');
      if (active && hljs.getLanguage(language))
        setHighlight(hljs.highlight(text, { language }).value);
    }
    void render().catch(() => {
      /* 保留源码 */
    });
    return () => {
      active = false;
    };
  }, [language, text]);
  if (language === 'mermaid') return <NoteDiagram text={text} />;
  return (
    <pre>
      {highlight ? (
        <code
          className="hljs"
          dangerouslySetInnerHTML={{ __html: highlight }}
        />
      ) : (
        <code>{text}</code>
      )}
    </pre>
  );
}

// 在 Markdown 解析前保护公式里的反斜杠、下划线等，跳过代码围栏及行内代码。
function prepare(text: string) {
  const formulas: { tex: string; display: boolean }[] = [];
  const source = noteMarkdown(text).replace(
    /^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^ {0,3}\1[ \t]*$|(?![\s\S]))|(`+)[^\n]*?\2|\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([^\n]+?)\\\)|(?<![\\$])\$(?![\s$])([^\n$]+?)(?<!\s)\$(?![\d$])/gm,
    (match, fence, inline, block, bracket, paren, dollar) => {
      if (fence || inline) return match;
      formulas.push({
        tex: (block ?? bracket ?? paren ?? dollar).trim(),
        display: !!(block || bracket),
      });
      return '`gw-formula-' + formulas.length + '`';
    },
  );
  return { source, formulas };
}

export default memo(function NoteBody({ text }: { text: string }) {
  const { source, formulas } = prepare(text);
  return (
    <Markdown
      remarkPlugins={[remarkGfm]}
      skipHtml
      components={{
        img: () => null,
        a: ({ href, children }) => (
          <a href={href} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        ),
        pre: ({ node, children }) => {
          const code = node?.children[0];
          if (code?.type !== 'element' || code.tagName !== 'code')
            return <pre>{children}</pre>;
          const language =
            String(code.properties.className ?? '')
              .match(/language-([\w+-]+)/)?.[1]
              ?.toLowerCase() ?? '';
          const value = code.children[0];
          const raw = value?.type === 'text' ? value.value : '';
          return (
            <CodeBlock
              key={language + ':' + raw}
              language={language}
              text={raw}
            />
          );
        },
        code: ({ children }) => {
          const id = String(children).match(/^gw-formula-(\d+)$/);
          const formula = id && formulas[Number(id[1]) - 1];
          return formula ? (
            <Formula key={formula.tex + formula.display} {...formula} />
          ) : (
            <code>{children}</code>
          );
        },
      }}
    >
      {source}
    </Markdown>
  );
});
