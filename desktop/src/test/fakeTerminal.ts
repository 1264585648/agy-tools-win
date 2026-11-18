// Stands in for the xterm-backed terminal in tests: xterm needs a real layout engine, and what
// the tests care about is what the app sends to a terminal and what it asks of it.

import type { Grid } from '../terminal/geometry';
import type { TerminalIo } from '../terminal/managed';

const decoder = new TextDecoder();

/** Every terminal created since the last `forgetTerminals`, oldest first. */
export const created: ManagedTerminal[] = [];
const registry = new Map<string, ManagedTerminal>();

export class ManagedTerminal {
  readonly written: Uint8Array[] = [];
  host: HTMLElement | undefined;
  disposed = false;
  fits = 0;
  focused = 0;

  constructor(
    readonly grid: Grid,
    readonly io: TerminalIo,
  ) {
    created.push(this);
  }

  /** Everything written to the screen, as text. */
  get text(): string {
    return this.written.map((bytes) => decoder.decode(bytes)).join('');
  }

  write(bytes: Uint8Array): void {
    this.written.push(bytes);
  }

  attach(host: HTMLElement): void {
    this.host = host;
  }

  fit(): void {
    this.fits += 1;
  }

  focus(): void {
    this.focused += 1;
  }

  dispose(): void {
    this.disposed = true;
  }
}

export function registerTerminal(id: string, terminal: ManagedTerminal): void {
  registry.set(id, terminal);
}

export function terminalOf(id: string): ManagedTerminal | undefined {
  return registry.get(id);
}

export function disposeTerminal(id: string): void {
  registry.get(id)?.dispose();
  registry.delete(id);
}

export function forgetTerminals(): void {
  created.length = 0;
  registry.clear();
}
