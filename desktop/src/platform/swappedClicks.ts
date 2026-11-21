/**
 * A quick tap on a macOS trackpad (press and release a few milliseconds apart) sometimes reaches
 * the page as "release, press". A browser never turns that into a click, so the button seems dead
 * until it is clicked again. This gives such a tap the click it should have produced.
 *
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - repairSwappedClicks: 安装修复，返回卸载函数
 * [POS] 触控板点击修复。macOS 触控板上极快的轻点有时以「先抬起后按下」到达页面，不会成为点击；
 *       这里补发应有的点击。
 */

/** A press this soon after a release, at the same place, is the other half of one swapped tap. */
const MAX_SWAP_MS = 100;
/** How far the pointer may be between the two events of one tap. */
const SAME_SPOT_PX = 4;

interface Release {
  at: number;
  x: number;
  y: number;
}

function isSwappedTap(release: Release | null, press: MouseEvent): boolean {
  return (
    release !== null &&
    press.timeStamp - release.at <= MAX_SWAP_MS &&
    Math.abs(press.clientX - release.x) <= SAME_SPOT_PX &&
    Math.abs(press.clientY - release.y) <= SAME_SPOT_PX
  );
}

function clickOf(press: MouseEvent): MouseEvent {
  return new MouseEvent('click', {
    bubbles: true,
    cancelable: true,
    composed: true,
    detail: 1,
    button: 0,
    screenX: press.screenX,
    screenY: press.screenY,
    clientX: press.clientX,
    clientY: press.clientY,
    ctrlKey: press.ctrlKey,
    shiftKey: press.shiftKey,
    altKey: press.altKey,
    metaKey: press.metaKey,
  });
}

/** Gives a swapped tap the click it should have produced. Returns the function that stops that. */
export function repairSwappedClicks(doc: Document): () => void {
  let pressed = false; // a press whose release has not arrived yet
  let release: Release | null = null; // a release that arrived without a press before it

  const onMouseDown = (event: MouseEvent) => {
    if (event.button !== 0) return;
    const swapped = isSwappedTap(release, event);
    release = null;
    pressed = !swapped;
    if (swapped) event.target?.dispatchEvent(clickOf(event));
  };

  const onMouseUp = (event: MouseEvent) => {
    if (event.button !== 0) return;
    if (pressed) pressed = false;
    else release = { at: event.timeStamp, x: event.clientX, y: event.clientY };
  };

  // Capture phase: no component can stop the events before they are seen.
  doc.addEventListener('mousedown', onMouseDown, true);
  doc.addEventListener('mouseup', onMouseUp, true);
  return () => {
    doc.removeEventListener('mousedown', onMouseDown, true);
    doc.removeEventListener('mouseup', onMouseUp, true);
  };
}
