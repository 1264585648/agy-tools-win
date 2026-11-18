// What the app remembers between runs, kept in localStorage. Anything unreadable falls back
// to a default: a stale or damaged entry must never stop the app from starting.

import type { ColorAssignments } from '../domain/palette';
import { AUTO } from '../domain/types';
import type { Family } from '../domain/types';

const PREFIX = 'agy.';
const MAX_RECENT = 6;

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

const isString = (value: unknown): value is string => typeof value === 'string';
const isStringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every(isString);
const isFamily = (value: unknown): value is Family => value === 'gemini' || value === 'claude';
const isColorMap = (value: unknown): value is ColorAssignments =>
  typeof value === 'object' &&
  value !== null &&
  Object.values(value).every((entry) => typeof entry === 'number');

export interface LaunchPrefs {
  cwd: string;
  recent: string[];
  account: string;
  model: string;
}

export function loadLaunch(): LaunchPrefs {
  return {
    cwd: read('cwd', isString, ''),
    recent: read('recent', isStringArray, []),
    account: read('account', isString, AUTO),
    model: read('model', isString, ''),
  };
}

export function saveLaunch(choice: { cwd: string; account: string; model: string }): void {
  const recent = [choice.cwd, ...read('recent', isStringArray, []).filter((dir) => dir !== choice.cwd)];
  write('cwd', choice.cwd);
  write('recent', recent.slice(0, MAX_RECENT));
  write('account', choice.account);
  write('model', choice.model);
}

export const loadColors = (): ColorAssignments => read('colors', isColorMap, {});
export const saveColors = (colors: ColorAssignments): void => {
  write('colors', colors);
};

export const loadFamily = (): Family => read('family', isFamily, 'gemini');
export const saveFamily = (family: Family): void => {
  write('family', family);
};
