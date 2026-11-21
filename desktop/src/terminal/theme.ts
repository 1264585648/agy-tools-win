/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - TERMINAL_THEME / TERMINAL_FONT / TERMINAL_FONT_SIZE / TERMINAL_LINE_HEIGHT: 终端外观常量
 * [POS] 终端外观。终端的字体与配色；两种外观下终端都保持深色。
 */

import type { ITheme } from '@xterm/xterm';

export const TERMINAL_FONT = '"SF Mono", "JetBrains Mono", Menlo, Monaco, "PingFang SC", monospace';
export const TERMINAL_FONT_SIZE = 13;
export const TERMINAL_LINE_HEIGHT = 1.2;

/** The terminal stays dark in both appearances: agy's colours are made for a dark background. */
export const TERMINAL_THEME: ITheme = {
  background: '#13141b',
  foreground: '#d9dbe6',
  cursor: '#b7a4fb',
  cursorAccent: '#13141b',
  selectionBackground: 'rgba(167, 139, 250, 0.32)',
  black: '#2a2c3a',
  red: '#f7768e',
  green: '#9ece6a',
  yellow: '#e0af68',
  blue: '#7aa2f7',
  magenta: '#bb9af7',
  cyan: '#7dcfff',
  white: '#c0c3d4',
  brightBlack: '#565a72',
  brightRed: '#ff8fa3',
  brightGreen: '#b2e07e',
  brightYellow: '#f0c47c',
  brightBlue: '#8fb4ff',
  brightMagenta: '#cbacff',
  brightCyan: '#94daff',
  brightWhite: '#eceef8',
};
