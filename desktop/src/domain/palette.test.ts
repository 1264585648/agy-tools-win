import { describe, expect, it } from 'vitest';
import { NEUTRAL, PALETTE, assignColors, colorOf } from './palette';

describe('assignColors', () => {
  it('gives new accounts distinct colours in order', () => {
    expect(assignColors({}, ['a', 'b', 'c'])).toEqual({ a: 0, b: 1, c: 2 });
  });

  it('keeps existing assignments when accounts come and go', () => {
    const before = assignColors({}, ['a', 'b', 'c']);
    const after = assignColors(before, ['b', 'c', 'd']);
    expect(after.b).toBe(1);
    expect(after.c).toBe(2);
    expect(after.d).toBe(0);
  });

  it('reuses the least used colour once the palette is exhausted', () => {
    const emails = Array.from({ length: PALETTE.length + 1 }, (_, index) => `u${index}`);
    const colors = assignColors({}, emails);
    expect(colors[`u${PALETTE.length}`]).toBe(0);
  });
});

describe('colorOf', () => {
  it('falls back to a neutral colour for unknown accounts', () => {
    expect(colorOf({ a: 1 }, 'a')).toBe(PALETTE[1]);
    expect(colorOf({}, 'x')).toBe(NEUTRAL);
    expect(colorOf({ a: 99 }, 'a')).toBe(NEUTRAL);
  });
});
