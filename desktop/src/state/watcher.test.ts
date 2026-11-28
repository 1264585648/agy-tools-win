import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { account, quotaOf } from '../bridge/mock-data';
import type { ClientsStatus } from '../domain/types';
import { installBridge, resetApp } from '../test/harness';
import { useAccounts } from './accounts';
import { useIde } from './ide';
import { useSettings } from './settings';
import { useUi } from './ui';
import { COOLDOWN_MS, RETRY_MS, checkLowQuota, resetLowQuotaMemory, startLowQuotaWatcher } from './watcher';

const toasts = () => useUi.getState().toasts.map((toast) => toast.message);

const clientsOn = (email: string): ClientsStatus => ({
  classic: { installed: true, running: true, email, target: 'classic' },
  ide: { installed: false, running: false, email: '', target: 'ide' },
  acp: { installed: false, running: false, email: '', target: 'acp' },
});

const snapshot = (current: string) => ({
  slot_email: null,
  clients: clientsOn(current),
  accounts: [
    account('low@gmail.com', { quota: quotaOf({ gw: 60, g5: 10, cw: 80, c5: 70 }) }),
    account('mid@gmail.com', { quota: quotaOf({ gw: 50, g5: 50, cw: 60, c5: 60 }) }),
    account('full@gmail.com', { quota: quotaOf({ gw: 95, g5: 90, cw: 100, c5: 100 }) }),
    account('dead@gmail.com', { quota: { state: 'auth_failed' } }),
  ],
});

beforeEach(() => {
  resetApp();
  resetLowQuotaMemory();
  useIde.setState(useIde.getInitialState(), true);
});

afterEach(() => {
  vi.useRealTimers();
});

describe('checkLowQuota', () => {
  it('reports a low current account once, and again only after it recovered', async () => {
    installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();

    await checkLowQuota();
    await checkLowQuota();
    expect(toasts()).toEqual(['当前账号 low 额度只剩 10%，可以切换到其它账号']);
  });

  it('stays quiet about accounts above the threshold, or when alerts are off', async () => {
    installBridge({ snapshot: snapshot('mid@gmail.com') });
    await useAccounts.getState().load();
    await checkLowQuota();
    expect(toasts()).toEqual([]);

    useSettings.getState().update({ alertLow: false, lowQuotaPct: 80 });
    await checkLowQuota();
    expect(toasts()).toEqual([]);
  });

  it('watches only the family the user chose', async () => {
    installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    useSettings.getState().update({ watchFamily: 'claude' });

    await checkLowQuota();
    expect(toasts()).toEqual([]);
  });

  it('switches to the account with the most left, without launching a closed client', async () => {
    const bridge = installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true });
    const openClient = vi.spyOn(bridge, 'openClient');

    await checkLowQuota();

    expect(openClient).toHaveBeenCalledWith('classic', 'full@gmail.com', false);
    expect(toasts()).toEqual(['low 额度只剩 10%，已自动切换到 full（剩余 90%）']);
  });

  it('says so when no account has more to offer', async () => {
    const lonely = { ...snapshot('low@gmail.com'), accounts: snapshot('low@gmail.com').accounts.slice(0, 1) };
    const bridge = installBridge({ snapshot: lonely });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true });
    const openClient = vi.spyOn(bridge, 'openClient');

    await checkLowQuota();

    expect(openClient).not.toHaveBeenCalled();
    expect(toasts()).toEqual(['当前账号 low 额度只剩 10%，没有额度更多的账号可以切换']);
  });
});

describe('auto-switch guard rails', () => {
  it('still switches when auto-switch is turned on after the account was already reported', async () => {
    const bridge = installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    await checkLowQuota();
    const openClient = vi.spyOn(bridge, 'openClient');

    useSettings.getState().update({ autoSwitch: true });
    await checkLowQuota();

    expect(openClient).toHaveBeenCalledWith('classic', 'full@gmail.com', false);
  });

  it('retries a switch that failed, but only after a pause', async () => {
    const bridge = installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true });
    const openClient = vi.spyOn(bridge, 'openClient').mockRejectedValueOnce(new Error('客户端没有退出'));
    const start = Date.now();

    await checkLowQuota(start);
    await checkLowQuota(start + 60_000);
    expect(openClient).toHaveBeenCalledTimes(1);
    expect(toasts()).toContain('客户端没有退出');

    await checkLowQuota(start + RETRY_MS + 1);
    expect(openClient).toHaveBeenCalledTimes(2);
  });

  it('does not switch again during the cool-down, so two low accounts cannot bounce', async () => {
    const bridge = installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true, lowQuotaPct: 95 });
    const openClient = vi.spyOn(bridge, 'openClient');
    const start = Date.now();

    await checkLowQuota(start);
    expect(openClient).toHaveBeenCalledTimes(1);
    await checkLowQuota(start + 60_000);
    expect(openClient).toHaveBeenCalledTimes(1);
    expect(start + COOLDOWN_MS).toBeGreaterThan(start + 60_000);
  });

  it('leaves alone accounts whose numbers are old', async () => {
    const stale = snapshot('low@gmail.com');
    const full = stale.accounts[2];
    if (full?.quota.checked_at) full.quota.checked_at -= 3 * 3600;
    const bridge = installBridge({ snapshot: stale });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true });
    const openClient = vi.spyOn(bridge, 'openClient');

    await checkLowQuota();

    expect(openClient).toHaveBeenCalledWith('classic', 'mid@gmail.com', false);
  });

  it('waits while a refresh is still writing numbers', async () => {
    const bridge = installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true });
    useAccounts.setState({ refresh: { position: 1, total: 4 } });
    const openClient = vi.spyOn(bridge, 'openClient');

    await checkLowQuota();

    expect(openClient).not.toHaveBeenCalled();
  });

  it('decides on the latest state when another window switched meanwhile', async () => {
    const bridge = installBridge({ snapshot: snapshot('low@gmail.com') });
    await useAccounts.getState().load();
    useSettings.getState().update({ autoSwitch: true });
    // The tray switched the client to a healthy account; this window has not reloaded yet.
    await bridge.openClient('classic', 'mid@gmail.com', false);
    const openClient = vi.spyOn(bridge, 'openClient');

    await checkLowQuota();

    expect(openClient).not.toHaveBeenCalled();
  });
});

describe('startLowQuotaWatcher', () => {
  it('checks the current account on the chosen schedule, quietly, even in the background', async () => {
    vi.useFakeTimers();
    const bridge = installBridge({ snapshot: snapshot('mid@gmail.com') });
    await useAccounts.getState().load();
    useUi.getState().setBoot({ phase: 'ready' });
    useSettings.getState().update({ refreshMinutes: 5 });
    vi.spyOn(document, 'hasFocus').mockReturnValue(false);
    const refresh = vi.spyOn(bridge, 'startRefresh');
    const stop = startLowQuotaWatcher();

    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(refresh).toHaveBeenCalledWith(true, 'mid@gmail.com');

    useSettings.getState().update({ refreshMinutes: 0 });
    refresh.mockClear();
    await vi.advanceTimersByTimeAsync(30 * 60_000);
    expect(refresh).not.toHaveBeenCalled();
    stop();
  });

  it('reacts as soon as fresh numbers show the account is low', async () => {
    installBridge({ snapshot: snapshot('mid@gmail.com') });
    await useAccounts.getState().load();
    const stop = startLowQuotaWatcher();

    useSettings.getState().update({ lowQuotaPct: 55 });
    await vi.waitFor(() => {
      expect(toasts()).toEqual(['当前账号 mid 额度只剩 50%，可以切换到其它账号']);
    });
    stop();
  });
});
