import { describe, expect, it } from 'vitest';
import { isShortcut, shortcutKey, shortcutLabel } from './keys';

function key(init: KeyboardEventInit): KeyboardEvent {
  return new KeyboardEvent('keydown', init);
}

describe('shortcuts on Windows', () => {
  it('need Ctrl+Shift, so plain Ctrl keys stay with the terminal', () => {
    expect(isShortcut(key({ key: 'N', code: 'KeyN', ctrlKey: true, shiftKey: true }), false)).toBe(true);
    expect(isShortcut(key({ key: 'c', code: 'KeyC', ctrlKey: true }), false)).toBe(false);
    expect(isShortcut(key({ key: 'n', code: 'KeyN', metaKey: true }), false)).toBe(false);
    expect(isShortcut(key({ key: 'N', ctrlKey: true, shiftKey: true, altKey: true }), false)).toBe(false);
  });

  it('read the key as typed without Shift', () => {
    expect(shortcutKey(key({ key: '!', code: 'Digit1' }))).toBe('1');
    expect(shortcutKey(key({ key: 'F', code: 'KeyF' }))).toBe('f');
    expect(shortcutKey(key({ key: '+', code: 'Equal' }))).toBe('=');
    expect(shortcutKey(key({ key: '_', code: 'Minus' }))).toBe('-');
    expect(shortcutLabel('N', false)).toBe('Ctrl+Shift+N');
  });
});

describe('shortcuts on macOS', () => {
  it('use the command key alone', () => {
    expect(isShortcut(key({ key: 'n', metaKey: true }), true)).toBe(true);
    expect(isShortcut(key({ key: 'n', metaKey: true, ctrlKey: true }), true)).toBe(false);
    expect(shortcutKey(key({ key: '+' }))).toBe('+');
    expect(shortcutLabel('N', true)).toBe('⌘N');
  });
});
