/**
 * The user's preferences: where 「切换」 sends an account, how often quota is checked, and
 * when a low account is reported or replaced. Kept in localStorage, so the main window and the
 * tray popover (same origin) share them; a change in one is picked up by the other.
 *
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - Settings / SwitchTarget / WatchFamily: 设置项类型
 * - DEFAULT_SETTINGS / REFRESH_CHOICES: 默认值与刷新间隔选项
 * - useSettings: 设置仓库（读写并持久化）
 * - sanitizeSettings: 把任意输入收敛成合法设置
 * [POS] 用户设置。切换目标、切换后是否启动、额度刷新间隔、低额度阈值、提醒与自动切换。
 */

import { create } from 'zustand';

/** Which client 「切换」 acts on; `auto` is the first installed of desktop client, then IDE. */
export type SwitchTarget = 'auto' | 'classic' | 'ide';
/** Which quota the low-quota threshold looks at. */
export type WatchFamily = 'gemini' | 'claude' | 'both';

export interface Settings {
  switchTarget: SwitchTarget;
  /** Start the client after switching when it is not running. */
  launchAfterSwitch: boolean;
  /** Minutes between quota checks of the current account; 0 turns the schedule off. */
  refreshMinutes: number;
  /** Share left (percent) below which the current account counts as low. */
  lowQuotaPct: number;
  watchFamily: WatchFamily;
  alertLow: boolean;
  autoSwitch: boolean;
}

export const REFRESH_CHOICES: readonly number[] = [0, 5, 10, 15, 30, 60];

export const DEFAULT_SETTINGS: Settings = {
  switchTarget: 'auto',
  launchAfterSwitch: true,
  refreshMinutes: 10,
  lowQuotaPct: 20,
  watchFamily: 'both',
  alertLow: true,
  autoSwitch: false,
};

const KEY = 'agy.settings';

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

export function sanitizeSettings(value: unknown): Settings {
  const raw = isObject(value) ? value : {};
  const pick = <T>(key: keyof Settings, ok: (v: unknown) => v is T): T =>
    (ok(raw[key]) ? raw[key] : DEFAULT_SETTINGS[key]) as T;
  const lowRaw = raw.lowQuotaPct;
  return {
    switchTarget: pick<SwitchTarget>('switchTarget', (v): v is SwitchTarget =>
      v === 'auto' || v === 'classic' || v === 'ide'),
    launchAfterSwitch: pick<boolean>('launchAfterSwitch', (v): v is boolean => typeof v === 'boolean'),
    refreshMinutes: pick<number>('refreshMinutes', (v): v is number =>
      typeof v === 'number' && REFRESH_CHOICES.includes(v)),
    lowQuotaPct:
      typeof lowRaw === 'number' && Number.isFinite(lowRaw)
        ? Math.min(90, Math.max(1, Math.round(lowRaw)))
        : DEFAULT_SETTINGS.lowQuotaPct,
    watchFamily: pick<WatchFamily>('watchFamily', (v): v is WatchFamily =>
      v === 'gemini' || v === 'claude' || v === 'both'),
    alertLow: pick<boolean>('alertLow', (v): v is boolean => typeof v === 'boolean'),
    autoSwitch: pick<boolean>('autoSwitch', (v): v is boolean => typeof v === 'boolean'),
  };
}

function load(): Settings {
  try {
    const raw = localStorage.getItem(KEY);
    return sanitizeSettings(raw === null ? {} : JSON.parse(raw));
  } catch {
    return DEFAULT_SETTINGS;
  }
}

function save(settings: Settings): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(settings));
  } catch {
    // Storage unavailable: the change lasts until the app closes.
  }
}

interface SettingsState extends Settings {
  update: (change: Partial<Settings>) => void;
  /** Re-reads storage (another window changed it, or a test reset it). */
  reload: () => void;
}

export const useSettings = create<SettingsState>()((set, get) => ({
  ...load(),
  update: (change) => {
    const next = sanitizeSettings({ ...pickSettings(get()), ...change });
    save(next);
    set(next);
  },
  reload: () => {
    set(load());
  },
}));

export function pickSettings(state: Settings): Settings {
  const { switchTarget, launchAfterSwitch, refreshMinutes, lowQuotaPct, watchFamily, alertLow, autoSwitch } =
    state;
  return { switchTarget, launchAfterSwitch, refreshMinutes, lowQuotaPct, watchFamily, alertLow, autoSwitch };
}

if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === KEY) useSettings.getState().reload();
  });
}
