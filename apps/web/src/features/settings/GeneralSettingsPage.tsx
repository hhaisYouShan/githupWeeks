import { ApiError } from '../../services/http';

import type {
  GeneralSettings,
} from '../../services/contracts';

import {
  Button,
  State,
} from '../../shared/WeeklyUI';

import { useGeneralTheme } from './useGeneralTheme';

const themeLabels: Record<
  GeneralSettings['theme'],
  string
> = {
  system: '跟随系统',
  light: '浅色',
  dark: '深色',
};

export default function GeneralSettingsPage() {
  const {
    query,
    save,
    saving,
    changeTheme,
  } = useGeneralTheme();

  if (query.isPending) {
    return (
      <State
        kind="loading"
        title="加载常规设置"
      />
    );
  }

  if (query.isError) {
    return (
      <State
        kind="error"
        title={query.error.message}
        retry={() => void query.refetch()}
      />
    );
  }

  return (
    <section>
      <h2>主题</h2>

      <div
        className="gw-toolbar"
        role="group"
        aria-label="主题设置"
      >
        {(
          ['system', 'light', 'dark'] as const
        ).map(theme => (
          <Button
            key={theme}
            disabled={saving}
            aria-pressed={
              query.data.theme === theme
            }
            onClick={() => changeTheme(theme)}
          >
            {themeLabels[theme]}
          </Button>
        ))}
      </div>

      {saving && (
        <p role="status">正在保存主题设置…</p>
      )}

      {save.isError && (
        <State
          kind="error"
          title={
            save.error instanceof ApiError &&
            save.error.status === 409
              ? '设置已被其他操作更新，请核对最新设置后重新保存'
              : save.error.message
          }
        />
      )}
    </section>
  );
}
