import { useEffect, useRef, useState } from 'react';
import { usePreferences } from '../../stores/preferences';

export function diagramPalette(dark: boolean) {
  const ink = dark ? '#f4f1ec' : '#25241f';
  const line = dark ? '#b7becb' : '#535c69';
  const surface = dark ? '#202126' : '#faf9f7';
  const node = dark ? '#29384b' : '#e8f1ff';
  const border = dark ? '#8db6e6' : '#4676ab';
  const accent = dark ? '#ffab70' : '#b74412';
  return {
    darkMode: dark,
    background: surface,
    textColor: ink,
    lineColor: line,
    fontFamily: 'system-ui, PingFang SC, Microsoft YaHei, sans-serif',
    fontSize: '16px',
    primaryColor: node,
    primaryTextColor: ink,
    primaryBorderColor: border,
    secondaryColor: dark ? '#433027' : '#fff0e5',
    secondaryTextColor: ink,
    secondaryBorderColor: accent,
    tertiaryColor: surface,
    tertiaryTextColor: ink,
    tertiaryBorderColor: line,
    clusterBkg: dark ? '#25272e' : '#f2f4f7',
    clusterBorder: dark ? '#636e80' : '#a3abba',
    edgeLabelBackground: surface,
    nodeTextColor: ink,
    actorBkg: node,
    actorBorder: border,
    actorTextColor: ink,
    actorLineColor: line,
    signalColor: line,
    signalTextColor: ink,
    noteBkgColor: dark ? '#433027' : '#fff0e5',
    noteTextColor: ink,
    noteBorderColor: accent,
    labelTextColor: ink,
    labelBoxBkgColor: node,
    loopTextColor: ink,
    stateBkg: node,
    stateBorder: border,
    stateLabelColor: ink,
    transitionColor: line,
    transitionLabelColor: ink,
    labelBackgroundColor: surface,
  };
}

export function diagramImage(svg: string) {
  const root = new DOMParser().parseFromString(
    svg,
    'image/svg+xml',
  ).documentElement;
  const [, , width, height] = (root.getAttribute('viewBox') ?? '')
    .trim()
    .split(/[ ,]+/)
    .map(Number);
  if (root.localName !== 'svg' || !(width > 0 && height > 0))
    throw new Error('Invalid diagram');
  root.setAttribute('width', String(width));
  root.setAttribute('height', String(height));
  root.style.removeProperty('max-width');
  root.style.removeProperty('width');
  root.style.removeProperty('height');
  const url =
    'data:image/svg+xml;charset=utf-8,' +
    encodeURIComponent(new XMLSerializer().serializeToString(root));
  return { url, width };
}

let serial = 0;
export default function NoteDiagram({ text }: { text: string }) {
  const theme = usePreferences((s) => s.theme);
  const panel = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  const [dark, setDark] = useState(false);
  const [full, setFull] = useState(false);
  const [image, setImage] = useState<ReturnType<typeof diagramImage>>();
  const [failed, setFailed] = useState(false);
  const [zoom, setZoom] = useState<number | null>(null);

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const update = () =>
      setDark(theme === 'system' ? media.matches : theme === 'dark');
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, [theme]);

  useEffect(() => {
    if (!window.IntersectionObserver) {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: '500px' },
    );
    observer.observe(panel.current!);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!visible) return;
    let active = true;
    setFailed(false);
    async function render() {
      if (
        text.length > 20000 ||
        /^\s*---|%%\s*\{|<\/?(?:script|iframe|img)|https?:\/\//im.test(text)
      )
        throw new Error();
      const { default: mermaid } = await import('mermaid');
      if (!active) return;
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        suppressErrorRendering: true,
        htmlLabels: false,
        theme: 'base',
        themeVariables: diagramPalette(dark),
        flowchart: {
          useMaxWidth: false,
          nodeSpacing: 32,
          rankSpacing: 46,
          padding: 12,
        },
        sequence: {
          useMaxWidth: false,
          actorFontSize: 16,
          messageFontSize: 16,
          wrap: true,
        },
        state: { useMaxWidth: false },
      });
      const { svg } = await mermaid.render('noteDiagram' + ++serial, text);
      if (active) setImage(diagramImage(svg));
    }
    void render().catch(() => {
      if (active) setFailed(true);
    });
    return () => {
      active = false;
    };
  }, [visible, dark, text]);

  useEffect(() => {
    const change = () => setFull(document.fullscreenElement === panel.current);
    document.addEventListener('fullscreenchange', change);
    return () => document.removeEventListener('fullscreenchange', change);
  }, []);

  function scale(delta: number) {
    const current = panel.current?.querySelector('img')?.clientWidth ?? 0;
    const percent = Math.round((current / (image?.width || 1)) * 100);
    setZoom(Math.max(10, Math.min(300, (zoom || percent) + delta)));
  }

  return (
    <div ref={panel} className="gw-note-diagram">
      {failed ? (
        <pre>{text}</pre>
      ) : !image ? (
        <div className="gw-diagram-loading">正在加载图表…</div>
      ) : (
        <>
          <div className="gw-diagram-tools" role="group" aria-label="图表操作">
            <button
              type="button"
              aria-label="缩小图表"
              disabled={zoom === 10}
              onClick={() => scale(-15)}
            >
              −
            </button>
            <button
              type="button"
              title="恢复原始大小"
              onClick={() => setZoom(100)}
            >
              {!zoom ? '原始大小' : zoom + '%'}
            </button>
            <button
              type="button"
              aria-label="放大图表"
              disabled={zoom === 300}
              onClick={() => scale(15)}
            >
              ＋
            </button>
            <button type="button" onClick={() => setZoom(0)}>
              适应宽度
            </button>
            {document.fullscreenEnabled && (
              <button
                type="button"
                onClick={() =>
                  void (full
                    ? document.exitFullscreen()
                    : panel.current?.requestFullscreen())
                }
              >
                {full ? '退出全屏' : '全屏'}
              </button>
            )}
          </div>
          <div
            className="gw-diagram-viewport"
            tabIndex={0}
            aria-label="图表滚动区域"
          >
            <img
              alt="Mermaid 图表"
              src={image.url}
              style={{
                width:
                  zoom === 0
                    ? '100%'
                    : zoom === null
                      ? `clamp(${image.width * 0.85}px, 100%, ${image.width}px)`
                      : (image.width * zoom) / 100,
              }}
            />
          </div>
        </>
      )}
    </div>
  );
}
