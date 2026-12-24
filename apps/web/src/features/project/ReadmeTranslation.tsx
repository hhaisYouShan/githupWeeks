import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { request } from '../../services/http';
import { Button } from '../../shared/WeeklyUI';
import type { Readme } from '../../services/contracts';

type Node = {
  type: string;
  value?: string;
  children?: Node[];
  position?: { start: { offset?: number }; end: { offset?: number } };
};
type Result = { model_id: string; segments: string[] };

export function useReadmeTranslation(readme: Readme) {
  const client = useQueryClient();
  const [saved, setSaved] = useState(() => new Map(Object.entries(readme.translation ?? {})));
  const [revision, setRevision] = useState(readme.translation_revision);
  const [draft, setDraft] = useState(new Map<string, string>());
  const translations = saved.size ? saved : draft;
  const [show, setShow] = useState(!!readme.translation);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  const model = useRef<string | undefined>(undefined);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  // 仅修改 Markdown 语法树的普通文本节点。模型输出不会再次作为 Markdown 解析。
  const segments = new Set<string>();
  function translateText() {
    function visit(node: Node) {
      if (node.type === 'text' && node.value && node.position) {
        const raw = readme.markdown?.slice(node.position.start.offset, node.position.end.offset).trim();
        if (!raw || !/\p{L}/u.test(raw) || /^(https?:\/\/|mailto:)/i.test(raw)) return;
        const pieces = raw.match(/[\s\S]{1,1100}(?:\s+|$)|[\s\S]{1,1100}/gu) ?? [];
        for (const piece of pieces) if (piece.trim()) segments.add(piece.trim());
        if (show && pieces.some(piece => translations.has(piece.trim()))) {
          const text = pieces.map(piece => piece.replace(/\S[\s\S]*?(?=\s*$)/u,
            value => translations.get(value) ?? value)).join('');
          node.value = node.value.replace(/\S[\s\S]*?(?=\s*$)/u, () => text);
        }
      } else node.children?.forEach(visit);
    }
    return visit;
  }

  async function start() {
    if (active.current) return;
    const remaining = [...segments].filter(segment => !draft.has(segment));
    if (!segments.size) return setError('没有可翻译的正文');
    setShow(true);
    setError('');
    const controller = new AbortController();
    active.current = controller;
    const done = new Map(draft);

    try {
      for (let i = 0; i < remaining.length;) {
        const batch: string[] = [];
        let size = 0;
        while (i < remaining.length && batch.length < 4 && size + remaining[i].length <= 1400) {
          size += remaining[i].length;
          batch.push(remaining[i++]);
        }
        setProgress(`翻译中 · ${done.size}/${segments.size}`);
        const result = await request<Result>(`/repositories/${readme.repository_id}/readme/translate`, {
          method: 'POST', signal: controller.signal, timeoutMs: 180000,
          body: { segments: batch, content_version: readme.content_version, model_id: model.current },
        });
        if (controller.signal.aborted) return;
        model.current = result.model_id;
        batch.forEach((part, index) => done.set(part, result.segments[index]));
        setDraft(new Map(done));
      }
      setProgress('正在保存译文…');
      const next = await request<number>(`/repositories/${readme.repository_id}/readme/translation`, {
        method: 'PUT', signal: controller.signal,
        body: { content_hash: readme.content_hash, revision, segments: Object.fromEntries(done) },
      });
      setRevision(next);
      setSaved(done);
      setDraft(new Map());
      model.current = undefined;
      void client.invalidateQueries({ queryKey: ['project'] });
    } catch (err) {
      if (!controller.signal.aborted) {
        if (err instanceof Error && err.message.includes('翻译模型已切换')) {
          model.current = undefined;
          setDraft(new Map());
        }
        setError(err instanceof Error ? err.message : '翻译失败，请重试');
      }
    } finally {
      if (active.current === controller) {
        active.current = null;
        setProgress('');
      }
    }
  }

  const controls = readme.markdown && <>
    {!saved.size && revision > 0 && <span role="status">README 已更新，请重新翻译</span>}
    {progress && <span role="status">{progress}</span>}
    {error && <span role="alert">{error}{saved.size > 0 && '，已保留上次译文'}</span>}
    {translations.size > 0 && (
      <Button onClick={() => setShow(!show)}>{show ? '显示原文' : '显示中文'}</Button>
    )}
    {progress ? (
      <Button disabled={progress === '正在保存译文…'} onClick={() => active.current?.abort()}>停止翻译</Button>
    ) : (
      <Button onClick={() => void start()}>
        {draft.size ? '继续翻译' : error ? '重试翻译' : revision ? '重新翻译' : '翻译成中文'}
      </Button>
    )}
  </>;
  return { translateText, controls };
}
