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
    title: string,
  ) {
    return request<RepositoryNote>(
      base(repositoryId),
      {
        method: 'POST',
        body: { title, content },
      },
    );
  },

  update(
    repositoryId: string,
    noteId: string,
    content: string,
    title: string,
    revision: number,
  ) {
    return request<RepositoryNote>(
      `${base(repositoryId)}/${encodeURIComponent(noteId)}`,
      {
        method: 'PUT',
        body: { title, content, revision },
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
