import { request } from './http';

import type {
  RepositoryNote,
  RepositoryNotePage,
  RepositoryNoteDeleted,
} from './contracts';

function base(repositoryId: string) {
  return `/repositories/${encodeURIComponent(repositoryId)}/notes`;
}

export const notesService = {
  list(
    repositoryId: string,
    page = 1,
    signal?: AbortSignal,
  ) {
    return request<RepositoryNotePage>(
      `${base(repositoryId)}?page=${page}`,
      { signal },
    );
  },

  create(
    repositoryId: string,
    content: string,
  ) {
    return request<RepositoryNote>(
      base(repositoryId),
      {
        method: 'POST',
        body: { content },
      },
    );
  },

  update(
    repositoryId: string,
    noteId: string,
    content: string,
    revision: number,
  ) {
    return request<RepositoryNote>(
      `${base(repositoryId)}/${encodeURIComponent(noteId)}`,
      {
        method: 'PUT',
        body: { content, revision },
      },
    );
  },

  remove(
    repositoryId: string,
    noteId: string,
    revision: number,
  ) {
    return request<RepositoryNoteDeleted>(
      `${base(repositoryId)}/${encodeURIComponent(noteId)}?revision=${revision}`,
      {
        method: 'DELETE',
      },
    );
  },
};
