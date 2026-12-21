import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';

import { useEffect } from 'react';

import { usePreferences } from '../../stores/preferences';

import {
  ApiError,
  captureDataEpoch,
} from '../../services/http';

import { settingsService } from '../../services/settings';

import type {
  GeneralSettings,
} from '../../services/contracts';

const GENERAL_QUERY_KEY = ['settings', 'general'] as const;
const THEME_MUTATION_KEY = ['settings', 'general', 'theme'] as const;

export function useGeneralTheme(enabled = true) {
  const client = useQueryClient();

  const setTheme = usePreferences(
    state => state.setTheme,
  );

  const query = useQuery({
    queryKey: GENERAL_QUERY_KEY,

    queryFn: ({ signal }) =>
      settingsService.general(signal),

    enabled,

    staleTime: 30_000,

    retry: false,
  });

  const saving = useIsMutating({
    mutationKey: THEME_MUTATION_KEY,
  }) > 0;

  useEffect(() => {
    if (
      enabled &&
      query.isSuccess &&
      query.data &&
      !saving
    ) {
      setTheme(query.data.theme);
    }
  }, [
    enabled,
    query.isSuccess,
    query.data,
    saving,
    setTheme,
  ]);

  const save = useMutation({
    mutationKey: THEME_MUTATION_KEY,

    mutationFn: settingsService.saveGeneral,

    onMutate: async () => {
      const valid = captureDataEpoch();

      await client.cancelQueries({
        queryKey: GENERAL_QUERY_KEY,
        exact: true,
      });

      return valid;
    },

    onSuccess: (data, _variables, valid) => {
      if (!valid?.()) return;

      client.setQueryData(
        GENERAL_QUERY_KEY,
        data,
      );

      setTheme(data.theme);
    },

    onError: (error, _variables, valid) => {
      if (!valid?.()) return;

      const current = client.getQueryData<GeneralSettings>(
        GENERAL_QUERY_KEY,
      );

      if (current) {
        setTheme(current.theme);
      }

      if (
        error instanceof ApiError &&
        error.status === 409
      ) {
        void client.invalidateQueries({
          queryKey: GENERAL_QUERY_KEY,
          exact: true,
        });
      }
    },
  });

  function changeTheme(
    theme: GeneralSettings['theme'],
  ) {
    if (
      !enabled ||
      !query.data ||
      saving ||
      save.isPending ||
      query.data.theme === theme
    ) {
      return;
    }

    if (
      client.isMutating({
        mutationKey: THEME_MUTATION_KEY,
      }) > 0
    ) {
      return;
    }

    save.mutate({
      ...query.data,
      theme,
    });
  }

  return {
    query,
    save,
    saving: saving || save.isPending,
    changeTheme,
  };
}
