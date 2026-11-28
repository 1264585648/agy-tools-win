import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAccounts } from './accounts';
import { installBridge, resetApp } from '../test/harness';
import { installedTargets, launchableTargets, useIde } from './ide';
import { useUi } from './ui';

const toasts = () => useUi.getState().toasts.map((toast) => toast.message);

beforeEach(() => {
  resetApp();
  useIde.setState(useIde.getInitialState(), true);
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

    expect(openClient).toHaveBeenCalledWith('ide', 'alice@gmail.com');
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

    expect(toasts().some((message) => message.includes('无感切换'))).toBe(true);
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
