import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { installBridge, resetApp } from '../test/harness';
import { useAccounts } from './accounts';
import { useUi } from './ui';
import { boot, checkForUpdate, connect, startQuotaTimer, startUpdateTimer } from './wiring';

const HEALTHY = { agy_installed: true, hook_problem: null, recovered_login: false };
const bootState = () => useUi.getState().boot;
const toasts = () => useUi.getState().toasts.map((toast) => toast.message);

beforeEach(() => {
  vi.useFakeTimers();
  resetApp();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('boot', () => {
  it('loads everything the first screen needs, then opens', async () => {
    const bridge = installBridge();

    await boot(bridge);

    expect(bootState()).toEqual({ phase: 'ready' });
    expect(useAccounts.getState().snapshot?.accounts).toHaveLength(4);
  });

  it('stops with an explanation when agy is not installed', async () => {
    const bridge = installBridge({ health: { ...HEALTHY, agy_installed: false } });

    await boot(bridge);

    expect(bootState()).toMatchObject({ phase: 'blocked', title: '没有找到 Antigravity' });
    expect(useAccounts.getState().snapshot).toBeNull();
  });

  it('stops with the reason when something cannot be read', async () => {
    const bridge = installBridge();
    vi.spyOn(bridge, 'accounts').mockRejectedValueOnce(new Error('读取账号失败'));

    await boot(bridge);

    expect(bootState()).toEqual({ phase: 'blocked', title: '无法启动', detail: '读取账号失败' });
  });

  it('mentions a login it recovered', async () => {
    const bridge = installBridge({ health: { ...HEALTHY, recovered_login: true } });

    await boot(bridge);

    expect(toasts()).toEqual(['已恢复上次被中断的账号登录']);
  });
});

describe('connect', () => {
  it('opens the page the menu asks for', () => {
    const bridge = installBridge();
    const stop = connect(bridge);

    bridge.controls.emitMenu('accounts');

    expect(useUi.getState().page).toBe('accounts');
    stop();
  });

  it('stops listening once disconnected', () => {
    const bridge = installBridge();
    connect(bridge)();

    bridge.controls.emitMenu('accounts');

    expect(useUi.getState().page).toBe('dashboard');
  });
});

describe('startQuotaTimer', () => {
  it('refreshes quota every few minutes while the app is ready', async () => {
    const bridge = installBridge();
    const start = vi.spyOn(bridge, 'startRefresh');
    useUi.getState().setBoot({ phase: 'ready' });
    const stop = startQuotaTimer();

    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(start).toHaveBeenCalledTimes(1);

    stop();
    useAccounts.getState().handleRefresh({ event: 'exit', code: 0 });
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(start).toHaveBeenCalledTimes(1);
  });

  it('does nothing before the app is ready', async () => {
    const bridge = installBridge();
    const start = vi.spyOn(bridge, 'startRefresh');
    const stop = startQuotaTimer();

    await vi.advanceTimersByTimeAsync(10 * 60_000);

    expect(start).not.toHaveBeenCalled();
    stop();
  });

  it('refreshes when the window comes back after a long time away', () => {
    const bridge = installBridge();
    const start = vi.spyOn(bridge, 'startRefresh');
    useUi.getState().setBoot({ phase: 'ready' });
    const stop = startQuotaTimer();

    window.dispatchEvent(new Event('focus'));

    expect(start).toHaveBeenCalledTimes(1);
    stop();
  });

  it('stays silent overnight when the window is unfocused or hidden', async () => {
    const bridge = installBridge();
    const start = vi.spyOn(bridge, 'startRefresh');
    const hasFocusSpy = vi.spyOn(document, 'hasFocus').mockReturnValue(false);
    useUi.getState().setBoot({ phase: 'ready' });
    const stop = startQuotaTimer();

    await vi.advanceTimersByTimeAsync(30 * 60_000);
    window.dispatchEvent(new Event('focus'));
    expect(start).not.toHaveBeenCalled();

    hasFocusSpy.mockReturnValue(true);
    document.dispatchEvent(new Event('visibilitychange'));
    expect(start).toHaveBeenCalledTimes(1);

    useAccounts.getState().handleRefresh({ event: 'exit', code: 0 });
    await vi.advanceTimersByTimeAsync(4 * 60_000);
    window.dispatchEvent(new Event('focus'));
    expect(start).toHaveBeenCalledTimes(1);

    hasFocusSpy.mockRestore();
    stop();
  });
});

describe('update checks', () => {
  it('stores available update once, ignores dismissed version, and re-checks on focus cooldown and interval', async () => {
    const release = {
      version: '1.0.2',
      url: 'https://github.com/lyleway/agy-tools/releases/tag/v1.0.2',
      download_url: 'https://github.com/lyleway/agy-tools/releases/download/v1.0.2/app.tar.gz',
    };
    const bridge = installBridge({ update: release });
    const check = vi.spyOn(bridge, 'checkUpdate');
    useUi.getState().setBoot({ phase: 'ready' });
    const stop = startUpdateTimer(bridge);

    await checkForUpdate(bridge);
    expect(useUi.getState().updateState).toEqual({ kind: 'available', update: release });

    // Dismissing hides this version across subsequent periodic checks.
    useUi.getState().dismissUpdate();
    expect(useUi.getState().updateState).toBeNull();
    await checkForUpdate(bridge);
    expect(useUi.getState().updateState).toBeNull();

    // Focus before cooldown does not re-probe; focus after 30 minutes does.
    window.dispatchEvent(new Event('focus'));
    expect(check).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(31 * 60_000);
    window.dispatchEvent(new Event('focus'));
    expect(check).toHaveBeenCalledTimes(3);

    // 6-hour interval also checks when a newer version is published.
    check.mockResolvedValueOnce({ ...release, version: '1.0.3' });
    await vi.advanceTimersByTimeAsync(6 * 3_600_000);
    expect(useUi.getState().updateState).toEqual({
      kind: 'available',
      update: { ...release, version: '1.0.3' },
    });

    stop();
  });
});
