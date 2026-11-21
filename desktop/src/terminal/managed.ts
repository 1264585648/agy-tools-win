/**
 * One xterm instance per session. It lives outside React so that output arriving before the
 * view exists, and the scrollback of sessions in the background, are kept.
 *
 * [INPUT]
 * - terminal/geometry::Grid (POS: 终端尺寸估算)
 * - terminal/theme::TERMINAL_FONT, TERMINAL_FONT_SIZE, TERMINAL_LINE_HEIGHT, TERMINAL_THEME (POS:
 *   终端外观)
 * [OUTPUT]
 * - ManagedTerminal: 一个会话的终端
 * - registerTerminal / terminalOf / disposeTerminal: 终端注册表
 * - TerminalIo: 终端与后端的输入输出接口
 * [POS] 托管终端。每个会话一个 xterm 实例并放在 React 之外，使视图出现前的输出与后台会话的滚动内容
 *       都不丢失。
 */

import { FitAddon } from '@xterm/addon-fit';
import { WebLinksAddon } from '@xterm/addon-web-links';
import { Terminal } from '@xterm/xterm';
import type { Grid } from './geometry';
import {
  TERMINAL_FONT,
  TERMINAL_FONT_SIZE,
  TERMINAL_LINE_HEIGHT,
  TERMINAL_THEME,
} from './theme';

export interface TerminalIo {
  send: (data: string) => void;
  resize: (cols: number, rows: number) => void;
  openLink: (url: string) => void;
}

export class ManagedTerminal {
  private readonly terminal: Terminal;
  private readonly fitAddon = new FitAddon();
  private opened = false;
  private disposed = false;

  constructor(grid: Grid, io: TerminalIo) {
    this.terminal = new Terminal({
      cols: grid.cols,
      rows: grid.rows,
      fontFamily: TERMINAL_FONT,
      fontSize: TERMINAL_FONT_SIZE,
      lineHeight: TERMINAL_LINE_HEIGHT,
      theme: TERMINAL_THEME,
      cursorBlink: true,
      cursorStyle: 'bar',
      scrollback: 10_000,
      macOptionIsMeta: true,
      allowProposedApi: true,
    });
    this.terminal.loadAddon(this.fitAddon);
    this.terminal.loadAddon(
      new WebLinksAddon((_event, url) => {
        io.openLink(url);
      }),
    );
    this.terminal.onData((data) => {
      io.send(data);
    });
    this.terminal.onResize(({ cols, rows }) => {
      io.resize(cols, rows);
    });
  }

  write(bytes: Uint8Array): void {
    if (!this.disposed) this.terminal.write(bytes);
  }

  /** Puts the terminal into `host` (once) and fits it to the space there. */
  attach(host: HTMLElement): void {
    if (!this.opened) {
      this.terminal.open(host);
      this.opened = true;
    }
    this.fit();
  }

  /** Re-fits to the host; a hidden host has no size and is left alone. */
  fit(): void {
    const host = this.terminal.element?.parentElement;
    if (host && host.clientWidth > 0 && host.clientHeight > 0) this.fitAddon.fit();
  }

  focus(): void {
    this.terminal.focus();
  }

  dispose(): void {
    this.disposed = true;
    this.terminal.dispose();
  }
}

const terminals = new Map<string, ManagedTerminal>();

export function registerTerminal(id: string, terminal: ManagedTerminal): void {
  terminals.set(id, terminal);
}

export function terminalOf(id: string): ManagedTerminal | undefined {
  return terminals.get(id);
}

export function disposeTerminal(id: string): void {
  terminals.get(id)?.dispose();
  terminals.delete(id);
}
