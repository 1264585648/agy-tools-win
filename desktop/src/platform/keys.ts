/**
 * The app's keyboard shortcut chord, per platform.
 *
 * macOS: ⌘ + key. Windows/Linux: Ctrl + Shift + key, as in Windows Terminal: plain Ctrl
 * combinations (Ctrl+C, Ctrl+K, Ctrl+W, Ctrl+F …) belong to the program in the terminal.
 *
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - IS_MAC: 是否 macOS
 * - isShortcut / shortcutKey: 判断快捷键组合、取与 Shift 无关的按键
 * - shortcutLabel: 界面上显示的快捷键文字
 * [POS] 快捷键平台适配。
 */

export const IS_MAC: boolean =
  typeof navigator !== 'undefined' && /mac/i.test(navigator.platform || navigator.userAgent);

/** Whether `event` carries the app's shortcut modifiers (Alt never does). */
export function isShortcut(event: KeyboardEvent, mac: boolean = IS_MAC): boolean {
  if (event.altKey) return false;
  return mac
    ? event.metaKey && !event.ctrlKey
    : event.ctrlKey && event.shiftKey && !event.metaKey;
}

/** The key pressed, as typed without Shift: Ctrl+Shift+1 is "1", not "!". */
export function shortcutKey(event: KeyboardEvent): string {
  const code = event.code || '';
  if (/^Digit[0-9]$/.test(code)) return code.slice(5);
  if (/^Key[A-Z]$/.test(code)) return code.slice(3).toLowerCase();
  if (code === 'Equal' || code === 'NumpadAdd') return '=';
  if (code === 'Minus' || code === 'NumpadSubtract') return '-';
  return event.key.toLowerCase();
}

/** "⌘N" on macOS, "Ctrl+Shift+N" elsewhere. */
export function shortcutLabel(key: string, mac: boolean = IS_MAC): string {
  return mac ? `⌘${key}` : `Ctrl+Shift+${key}`;
}
