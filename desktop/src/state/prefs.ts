/**
 * What the app remembers between runs, kept in localStorage. Anything unreadable falls back
 * to a default: a stale or damaged entry must never stop the app from starting.
 *
 * [INPUT]
 * - domain/palette::ColorAssignments (POS: 账号配色)
 * [OUTPUT]
 * - loadColors / saveColors: 账号颜色
 * [POS] 本地偏好。用 localStorage 记住账号颜色；读不出来就用默认值，绝不阻止应用启动。
 */

import type { ColorAssignments } from '../domain/palette';

const PREFIX = 'agy.';

function read<T>(key: string, accepts: (value: unknown) => value is T, fallback: T): T {
  try {
    const raw = localStorage.getItem(PREFIX + key);
    if (raw === null) return fallback;
    const parsed: unknown = JSON.parse(raw);
    return accepts(parsed) ? parsed : fallback;
  } catch {
    return fallback;
  }
}

function write(key: string, value: unknown): void {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value));
  } catch {
    // Storage full or unavailable: the setting is simply not remembered.
  }
}

const isColorMap = (value: unknown): value is ColorAssignments =>
  typeof value === 'object' &&
  value !== null &&
  Object.values(value).every((entry) => typeof entry === 'number');

export const loadColors = (): ColorAssignments => read('colors', isColorMap, {});
export const saveColors = (colors: ColorAssignments): void => {
  write('colors', colors);
};
