/** Native SSE reconnects using Last-Event-ID; close does not stop server generation. */
import type { components } from './schema';
export type EventData = components['schemas']['EventData'];
export type EventKind = 'snapshot' | 'delta' | 'status' | 'terminal' | 'reset' | 'heartbeat';

export function subscribeEvents(generationId: string | null,
  onEvent: (kind: EventKind, data: EventData) => void,
  onError: (error: unknown) => void): () => void {
  const url = generationId === null ? '/api/v1/events'
    : '/api/v1/generations/' + encodeURIComponent(generationId) + '/events';
  const source = new EventSource(url);
  const kinds: EventKind[] = ['snapshot', 'delta', 'status', 'terminal', 'reset', 'heartbeat'];
  for (const kind of kinds) {
    source.addEventListener(kind, (event: MessageEvent<string>) => {
      try {
        onEvent(kind, JSON.parse(event.data) as EventData);
        if (kind === 'terminal' && generationId !== null) source.close();
      } catch (error) { onError(error); }
    });
  }
  source.onerror = onError;
  return () => source.close();
}
