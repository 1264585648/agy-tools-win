import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import type { MockOptions } from './bridge/mock';
import { useUi } from './state/ui';
import { installBridge, resetApp } from './test/harness';

const SLOW = { timeout: 3000 };

function launch(options?: MockOptions) {
  const bridge = installBridge(options);
  render(<App />);
  return { bridge, user: userEvent.setup() };
}

beforeEach(() => {
  resetApp();
});

describe('opening the app', () => {
  it('opens on the dashboard with quota at a glance', async () => {
    launch();

    expect(await screen.findByRole('heading', { name: '仪表盘', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: '额度速览' })).toBeInTheDocument();
    expect(screen.getByRole('progressbar', { name: 'alice@gmail.com Gemini' })).toBeInTheDocument();
    expect(screen.queryByText(/会话/)).not.toBeInTheDocument();
  });

  it('explains what to do when agy is not installed', async () => {
    launch({ health: { agy_installed: false, hook_problem: null, recovered_login: false } });

    expect(await screen.findByRole('heading', { name: '没有找到 Antigravity' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '重试' })).toBeInTheDocument();
  });

  it('moves between the dashboard and the accounts page', async () => {
    const { user } = launch();
    await screen.findByRole('heading', { name: '仪表盘', level: 1 });

    await user.click(screen.getByRole('button', { name: '账号' }));
    expect(await screen.findByRole('heading', { name: '账号', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('table')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '仪表盘' }));
    expect(await screen.findByRole('heading', { name: '仪表盘', level: 1 })).toBeInTheDocument();
  });
});

describe('clients', () => {
  it('opens a client as it is, or switches it to a chosen account first', async () => {
    const { bridge, user } = launch();
    const openClient = vi.spyOn(bridge, 'openClient');
    const clients = within(await screen.findByRole('list', { name: '客户端' }));
    const classic = within(clients.getByText('Antigravity 客户端').closest('li') as HTMLElement);

    await user.click(classic.getByRole('button', { name: '打开' }));
    await waitFor(() => {
      expect(openClient).toHaveBeenLastCalledWith('classic', undefined);
    });

    await user.click(classic.getByRole('button', { name: '选择账号并打开 Antigravity 客户端' }));
    const menu = screen.getByRole('menu', { name: '选择账号并打开 Antigravity 客户端' });
    expect(within(menu).getByRole('menuitem', { name: /dave@gmail.com/ })).toBeDisabled();
    await user.click(within(menu).getByRole('menuitem', { name: /bob\.work@gmail\.com/ }));
    await waitFor(() => {
      expect(openClient).toHaveBeenLastCalledWith('classic', 'bob.work@gmail.com');
    });
    await waitFor(() => {
      expect(classic.getByText(/bob\.work/)).toBeInTheDocument();
    });
  });

  it('marks the account a client is signed in as', async () => {
    const { user } = launch({
      clients: {
        classic: { installed: true, running: true, email: 'carol@gmail.com', target: 'classic' },
        ide: { installed: false, running: false, email: '', target: 'ide' },
        acp: { installed: false, running: false, email: '', target: 'acp' },
      },
    });
    const clients = within(await screen.findByRole('list', { name: '客户端' }));
    expect(clients.getByText('运行中 · carol')).toBeInTheDocument();

    await user.click(clients.getByRole('button', { name: '选择账号并打开 Antigravity 客户端' }));
    expect(screen.getByRole('menuitem', { name: /carol@gmail.com当前/ })).toBeInTheDocument();
  });
});

describe('menu', () => {
  it('goes to the page the menu asks for', async () => {
    const { bridge } = launch();
    await screen.findByRole('heading', { name: '仪表盘', level: 1 });

    act(() => {
      bridge.controls.emitMenu('accounts');
    });

    expect(await screen.findByRole('heading', { name: '账号', level: 1 })).toBeInTheDocument();
    expect(useUi.getState().page).toBe('accounts');
  });
});

describe('clicks', () => {
  it('still work when macOS hands the page the release before the press of a quick tap', async () => {
    launch();
    const [add] = await screen.findAllByRole('button', { name: /添加账号/ });

    // Both in one step: how slowly a busy machine renders must not come between the two events.
    act(() => {
      for (const type of ['mouseup', 'mousedown']) {
        add?.dispatchEvent(new MouseEvent(type, { bubbles: true, clientX: 30, clientY: 40 }));
      }
    });

    expect(await screen.findByRole('dialog', { name: '添加账号' }, SLOW)).toBeInTheDocument();
  });
});
