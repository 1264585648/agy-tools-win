import { setBridge } from '../bridge';
import { createMockBridge } from '../bridge/mock';
import type { MockBridge, MockOptions } from '../bridge/mock';
import { useAccounts } from '../state/accounts';
import { useSettings } from '../state/settings';
import { useUi } from '../state/ui';

let installed: MockBridge | undefined;

/** Makes a simulated backend the one the app talks to. */
export function installBridge(options?: MockOptions): MockBridge {
  installed?.controls.dispose();
  installed = createMockBridge(options);
  setBridge(installed);
  return installed;
}

/** Puts the app back to how a fresh launch finds it. */
export function resetApp(): void {
  installed?.controls.dispose();
  installed = undefined;
  localStorage.clear();
  useSettings.getState().reload();
  useUi.setState(useUi.getInitialState(), true);
  useAccounts.setState(useAccounts.getInitialState(), true);
}
