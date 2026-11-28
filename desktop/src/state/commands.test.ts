import { beforeEach, describe, expect, it, vi } from 'vitest';
import { installBridge, resetApp } from '../test/harness';
import { handleMenu, requestApplyUpdate, requestQuit } from './commands';
import { useAccounts } from './accounts';
import { useUi } from './ui';

const RELEASE = { version: '1.0.3', url: 'https://example.invalid/r', download_url: 'https://example.invalid/r.zip' };

beforeEach(() => {
  resetApp();
});

describe('requestQuit', () => {
  it('quits straight away: nothing runs inside the app', () => {
    const bridge = installBridge();
    const quit = vi.spyOn(bridge, 'quit');

    requestQuit();

    expect(quit).toHaveBeenCalledTimes(1);
    expect(useUi.getState().dialogs).toEqual([]);
  });
});

describe('requestApplyUpdate', () => {
  it('restarts into a downloaded update without asking', () => {
    const bridge = installBridge();
    const apply = vi.spyOn(bridge, 'applyUpdate');
    useUi.getState().setUpdateState({ kind: 'ready', update: RELEASE });

    requestApplyUpdate();

    expect(apply).toHaveBeenCalledTimes(1);
    expect(useUi.getState().updateState?.kind).toBe('restarting');
  });

  it('does nothing before the update is ready', () => {
    const bridge = installBridge();
    const apply = vi.spyOn(bridge, 'applyUpdate');
    useUi.getState().setUpdateState({ kind: 'available', update: RELEASE });

    requestApplyUpdate();

    expect(apply).not.toHaveBeenCalled();
  });
});

describe('handleMenu', () => {
  it('goes to the accounts page', () => {
    installBridge();

    handleMenu('accounts');

    expect(useUi.getState().page).toBe('accounts');
  });

  it('refreshes quota on request', () => {
    const bridge = installBridge();
    const start = vi.spyOn(bridge, 'startRefresh');

    handleMenu('refresh-quota');

    expect(start).toHaveBeenCalledWith(true);
    expect(useAccounts.getState().refresh).not.toBeNull();
  });

  it('asks to quit', () => {
    const bridge = installBridge();
    const quit = vi.spyOn(bridge, 'quit');

    handleMenu('quit');

    expect(quit).toHaveBeenCalled();
  });
});
