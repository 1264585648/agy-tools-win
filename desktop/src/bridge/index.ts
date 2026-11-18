import type { Bridge } from './types';

export type {
  AddAccountEvent,
  Bridge,
  MenuAction,
  RefreshEvent,
  Unsubscribe,
} from './types';

let current: Bridge | undefined;

/** The backend bridge: the Tauri one inside the app, a simulated one in a plain browser. */
export async function loadBridge(): Promise<Bridge> {
  if (current) return current;
  const { isTauri } = await import('@tauri-apps/api/core');
  if (isTauri()) {
    current = (await import('./tauri')).tauriBridge;
  } else {
    const { createMockBridge } = await import('./mock');
    current = createMockBridge({ delay: 250 });
  }
  return current;
}

/** Replaces the bridge (tests). */
export function setBridge(bridge: Bridge): void {
  current = bridge;
}

export function getBridge(): Bridge {
  if (!current) throw new Error('The bridge is not loaded yet');
  return current;
}
