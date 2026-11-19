import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { repairSwappedClicks } from './swappedClicks';

interface Mouse {
  at: number;
  x?: number;
  y?: number;
  button?: number;
  metaKey?: boolean;
}

let button: HTMLButtonElement;
let label: HTMLSpanElement;
let clicks: MouseEvent[];
let stop: () => void;

beforeEach(() => {
  document.body.innerHTML = '<button><span>Go</span></button>';
  button = document.querySelector('button') as HTMLButtonElement;
  label = document.querySelector('span') as HTMLSpanElement;
  clicks = [];
  button.addEventListener('click', (event) => {
    clicks.push(event);
  });
  stop = repairSwappedClicks(document);
});

afterEach(() => {
  stop();
});

/** One mouse event as the page receives it, `at` milliseconds into the session. */
function mouse(type: 'mousedown' | 'mouseup', { at, x = 10, y = 20, button: which = 0, metaKey = false }: Mouse) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    button: which,
    clientX: x,
    clientY: y,
    metaKey,
  });
  Object.defineProperty(event, 'timeStamp', { value: at });
  label.dispatchEvent(event);
}

describe('a press and release delivered in the wrong order', () => {
  it('still clicks, on the element that was pressed', () => {
    mouse('mouseup', { at: 1000 });
    mouse('mousedown', { at: 1006 });

    expect(clicks).toHaveLength(1);
    expect(clicks[0]?.target).toBe(label);
  });

  it('keeps where and with which keys the press happened', () => {
    mouse('mouseup', { at: 1000, x: 40, y: 50 });
    mouse('mousedown', { at: 1006, x: 41, y: 50, metaKey: true });

    expect(clicks[0]).toMatchObject({ clientX: 41, clientY: 50, metaKey: true, button: 0, detail: 1 });
  });

  it('is repaired every time it happens', () => {
    mouse('mouseup', { at: 1000 });
    mouse('mousedown', { at: 1006 });
    mouse('mouseup', { at: 5000 });
    mouse('mousedown', { at: 5004 });

    expect(clicks).toHaveLength(2);
  });

  it('leaves the next ordinary click alone', () => {
    mouse('mouseup', { at: 1000 });
    mouse('mousedown', { at: 1006 });
    mouse('mousedown', { at: 2000 });
    mouse('mouseup', { at: 2050 });

    expect(clicks).toHaveLength(1);
  });
});

describe('everything else', () => {
  it('adds nothing to an ordinary press and release', () => {
    mouse('mousedown', { at: 1000 });
    mouse('mouseup', { at: 1004 });

    expect(clicks).toHaveLength(0);
  });

  it('ignores a release on its own, such as one that ends a press made outside the page', () => {
    mouse('mouseup', { at: 1000 });

    expect(clicks).toHaveLength(0);
  });

  it('ignores a press that comes long after a release', () => {
    mouse('mouseup', { at: 1000 });
    mouse('mousedown', { at: 1200 });

    expect(clicks).toHaveLength(0);
  });

  it('ignores a press somewhere else than the release', () => {
    mouse('mouseup', { at: 1000, x: 10, y: 20 });
    mouse('mousedown', { at: 1006, x: 300, y: 20 });

    expect(clicks).toHaveLength(0);
  });

  it('ignores buttons that do not click', () => {
    mouse('mouseup', { at: 1000, button: 2 });
    mouse('mousedown', { at: 1006, button: 2 });

    expect(clicks).toHaveLength(0);
  });

  it('stops repairing once removed', () => {
    stop();
    mouse('mouseup', { at: 1000 });
    mouse('mousedown', { at: 1006 });

    expect(clicks).toHaveLength(0);
  });
});
