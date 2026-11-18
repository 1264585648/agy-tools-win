// The terminal's size in characters, estimated before its first layout so the session can
// start at (almost) the right size.

import { TERMINAL_FONT, TERMINAL_FONT_SIZE, TERMINAL_LINE_HEIGHT } from './theme';

export interface Grid {
  cols: number;
  rows: number;
}

export interface Box {
  width: number;
  height: number;
}

const DEFAULT_GRID: Grid = { cols: 120, rows: 32 };
const MIN_GRID: Grid = { cols: 40, rows: 10 };
/** Space the terminal's pane gives up around it (padding and the session header), in pixels. */
const PADDING = { x: 24, y: 72 };
const FALLBACK_CELL: Box = { width: 7.8, height: Math.ceil(TERMINAL_FONT_SIZE * TERMINAL_LINE_HEIGHT) };

function measureCell(): Box {
  const context = document.createElement('canvas').getContext('2d');
  if (!context) return FALLBACK_CELL;
  context.font = `${String(TERMINAL_FONT_SIZE)}px ${TERMINAL_FONT}`;
  const width = context.measureText('W').width;
  return width > 0 ? { width, height: FALLBACK_CELL.height } : FALLBACK_CELL;
}

export function estimateGrid(pane: Box | null): Grid {
  if (pane === null || pane.width <= 0 || pane.height <= 0) return DEFAULT_GRID;
  const cell = measureCell();
  return {
    cols: Math.max(MIN_GRID.cols, Math.floor((pane.width - PADDING.x) / cell.width)),
    rows: Math.max(MIN_GRID.rows, Math.floor((pane.height - PADDING.y) / cell.height)),
  };
}
