import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAccounts } from './accounts';
import { installBridge, resetApp } from '../test/harness';
import { currentEmailOf, installedTargets, launchableTargets, switchTargetOf, useIde } from './ide';
import { useSettings } from './settings';
import { useUi } from './ui';

const toasts = () => useUi.getState().toasts.map((toast) => toast.message);

beforeEach(() => {
  resetApp();
  useIde.setState(useIde.getInitialState(), true);
  useSettings.getState().reload();
});

describe('desktop client & IDE switcher', () => {
  it('reads installed clients directly from the accounts snapshot', async () => {
    installBridge();
    await useAccounts.getState().load();
    const clients = useAccounts.getState().snapshot?.clients;
    expect(launchableTargets(clients).map((item) => item.target)).toEqual(['classic', 'ide']);
    expect(installedTargets(clients).map((item) => item.target)).toEqual(['classic', 'ide']);
  });

  it('switches Antigravity IDE account, reports the outcome, and refreshes snapshot', async () => {
    const bridge = installBridge();
    await useAccounts.getState().load();
    const openClient = vi.spyOn(bridge, 'openClient');

    await useIde.getState().open('ide', 'alice@gmail.com');

    expect(openClient).toHaveBeenCalledWith('ide', 'alice@gmail.com', true);
    expect(toasts().some((message) => message.includes('Antigravity IDE'))).toBe(true);
    expect(useIde.getState().opening).toBeNull();
  });

  it('reports hot-switching without restart when a running client switches in place', async () => {
    const bridge = installBridge({
      clients: {
        classic: { installed: true, running: true, email: 'bob.work@gmail.com', target: 'classic' },
        ide: { installed: false, running: false, email: '', target: 'ide' },
        acp: { installed: false, running: false, email: '', target: 'acp' },
      },
    });
    await useAccounts.getState().load();
    vi.spyOn(bridge, 'openClient').mockResolvedValue({
      target: 'classic',
      started: false,
      switched: true,
      hot_switched: true,
      email: 'alice@gmail.com',
      running: true,
    });

    await useIde.getState().open('classic', 'alice@gmail.com');

    expect(toasts().some((message) => message.includes('窗口无需重启'))).toBe(true);
    expect(useIde.getState().opening).toBeNull();
  });

  it('shows the core’s own words when it cannot open the client', async () => {
    const bridge = installBridge();
    vi.spyOn(bridge, 'openClient').mockRejectedValue(new Error('没有找到 Antigravity IDE'));

    await useIde.getState().open('ide', 'alice@gmail.com');

    expect(toasts()).toContain('没有找到 Antigravity IDE');
    expect(useIde.getState().opening).toBeNull();
  });
});

const ONLY_CLASSIC = {
  classic: { installed: true, running: false, email: 'carol@gmail.com', target: 'classic' as const },
  ide: { installed: false, running: false, email: '', target: 'ide' as const },
  acp: { installed: false, running: false, email: '', target: 'acp' as const },
};

describe('switch target', () => {
  it('uses the chosen client when it is installed, else the first installed one', () => {
    expect(switchTargetOf(ONLY_CLASSIC, 'ide')).toBe('classic');
    expect(switchTargetOf(ONLY_CLASSIC, 'auto')).toBe('classic');
    expect(switchTargetOf({ ...ONLY_CLASSIC, ide: { ...ONLY_CLASSIC.ide, installed: true } }, 'ide')).toBe('ide');
    expect(switchTargetOf(undefined, 'auto')).toBeNull();
    expect(currentEmailOf(ONLY_CLASSIC, 'auto')).toBe('carol@gmail.com');
  });
});

describe('switchTo', () => {
  it('switches the target client and launches it by default', async () => {
    const bridge = installBridge({ clients: ONLY_CLASSIC });
    await useAccounts.getState().load();
    const openClient = vi.spyOn(bridge, 'openClient');

    expect(await useIde.getState().switchTo('bob.work@gmail.com')).toBe(true);

    expect(openClient).toHaveBeenCalledWith('classic', 'bob.work@gmail.com', true);
    expect(toasts()).toContain('已切换账号并打开 Antigravity 客户端（bob.work）');
  });

  it('only switches when the settings say not to launch', async () => {
    const bridge = installBridge({ clients: ONLY_CLASSIC });
    await useAccounts.getState().load();
    useSettings.getState().update({ launchAfterSwitch: false });
    const openClient = vi.spyOn(bridge, 'openClient');

    await useIde.getState().switchTo('bob.work@gmail.com');

    expect(openClient).toHaveBeenCalledWith('classic', 'bob.work@gmail.com', false);
    expect(toasts()).toContain('已切换 Antigravity 客户端 账号（bob.work），下次打开生效');
  });

  it('says so when no client is installed', async () => {
    installBridge({ clients: { ...ONLY_CLASSIC, classic: { ...ONLY_CLASSIC.classic, installed: false } } });
    await useAccounts.getState().load();

    expect(await useIde.getState().switchTo('bob.work@gmail.com')).toBe(false);
    expect(toasts()).toContain('本机没有找到 Antigravity 客户端或 IDE，无法切换');
  });
});
