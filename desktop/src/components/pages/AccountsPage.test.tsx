import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mockToken } from '../../bridge/mock';
import { useAccounts } from '../../state/accounts';
import { maskToken } from '../../state/tokens';
import { useUi } from '../../state/ui';
import { installBridge, resetApp } from '../../test/harness';
import { DialogHost } from '../DialogHost';
import { AccountsPage } from './AccountsPage';

async function showPage() {
  const bridge = installBridge();
  await useAccounts.getState().load();
  render(
    <>
      <AccountsPage />
      <DialogHost />
    </>,
  );
  await screen.findByRole('table');
  return { bridge, user: userEvent.setup() };
}

const rowOf = (email: string): HTMLElement => {
  const row = screen.getByText(email).closest('tr');
  if (!row) throw new Error(`no row for ${email}`);
  return row;
};

const emailsShown = () =>
  within(screen.getByRole('table'))
    .getAllByRole('checkbox', { name: /^选择 / })
    .map((box) => box.getAttribute('aria-label')?.replace('选择 ', ''));

beforeEach(() => {
  resetApp();
});

describe('AccountsPage', () => {
  it('lists every account with both families of quota and its status', async () => {
    await showPage();

    expect(emailsShown()).toEqual(['alice@gmail.com', 'bob.work@gmail.com', 'carol@gmail.com', 'dave@gmail.com']);
    const bob = within(rowOf('bob.work@gmail.com'));
    expect(bob.getByRole('progressbar', { name: 'Gemini 5 小时额度' })).toHaveAttribute('aria-valuenow', '12');
    expect(bob.getByRole('progressbar', { name: 'Claude 每周额度' })).toHaveAttribute('aria-valuenow', '66');
    expect(within(rowOf('dave@gmail.com')).getByText('需要重新登录')).toBeInTheDocument();
  });

  it('searches and filters', async () => {
    const { user } = await showPage();

    await user.type(screen.getByRole('searchbox', { name: '搜索邮箱' }), 'bo');
    expect(emailsShown()).toEqual(['bob.work@gmail.com']);
    await user.clear(screen.getByRole('searchbox', { name: '搜索邮箱' }));

    await user.click(screen.getByRole('button', { name: '额度低' }));
    expect(emailsShown()).toEqual(['bob.work@gmail.com', 'carol@gmail.com']);
    await user.click(screen.getByRole('button', { name: '异常' }));
    expect(emailsShown()).toEqual(['dave@gmail.com']);
  });

  it('exports the RT of the selected accounts, or of all of them when none is selected', async () => {
    const { bridge, user } = await showPage();
    const exportTokens = vi.spyOn(bridge, 'exportTokens');

    await user.click(screen.getByRole('button', { name: '导出全部 RT' }));
    expect(exportTokens).toHaveBeenLastCalledWith([]);
    await waitFor(() => {
      expect(useUi.getState().toasts.map((toast) => toast.message)).toContain(
        '已导出 4 个账号的 RT 到 /Users/me/agy-refresh-tokens.json',
      );
    });

    await user.click(screen.getByRole('checkbox', { name: '选择 carol@gmail.com' }));
    await user.click(screen.getByRole('checkbox', { name: '选择 alice@gmail.com' }));
    await user.click(screen.getByRole('button', { name: '导出所选 RT' }));
    expect(exportTokens).toHaveBeenLastCalledWith(['alice@gmail.com', 'carol@gmail.com']);
  });

  it('never exports a selected account that a search has hidden', async () => {
    const { bridge, user } = await showPage();
    const exportTokens = vi.spyOn(bridge, 'exportTokens');

    await user.click(screen.getByRole('checkbox', { name: '选择 alice@gmail.com' }));
    await user.click(screen.getByRole('checkbox', { name: '选择 bob.work@gmail.com' }));
    await user.type(screen.getByRole('searchbox', { name: '搜索邮箱' }), 'bob');
    expect(screen.getByText('已选 1 个')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: '导出所选 RT' }));
    expect(exportTokens).toHaveBeenLastCalledWith(['bob.work@gmail.com']);
  });

  it('moves focus into a menu and gives it back to its button on Escape', async () => {
    const { user } = await showPage();
    const trigger = within(rowOf('bob.work@gmail.com')).getByRole('button', { name: '用 bob.work@gmail.com 打开客户端' });

    await user.click(trigger);
    expect(screen.getByRole('menuitem', { name: /Antigravity 客户端/ })).toHaveFocus();
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it('selects every shown account at once', async () => {
    const { bridge, user } = await showPage();
    const exportTokens = vi.spyOn(bridge, 'exportTokens');

    await user.click(screen.getByRole('button', { name: '异常' }));
    await user.click(screen.getByRole('checkbox', { name: '全选' }));
    await user.click(screen.getByRole('button', { name: '导出所选 RT' }));
    expect(exportTokens).toHaveBeenLastCalledWith(['dave@gmail.com']);
  });

  it('shows an account RT masked until asked, and copies it', async () => {
    const { user } = await showPage();
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    const token = mockToken('bob.work@gmail.com');

    await user.click(within(rowOf('bob.work@gmail.com')).getByRole('button', { name: 'RT' }));
    const dialog = await screen.findByRole('dialog', { name: '刷新令牌（RT）' });
    const value = await within(dialog).findByLabelText('刷新令牌');
    expect(value).toHaveTextContent(maskToken(token));
    expect(value).not.toHaveTextContent(token);

    await user.click(within(dialog).getByRole('button', { name: '显示' }));
    expect(value).toHaveTextContent(token);
    await user.click(within(dialog).getByRole('button', { name: '复制' }));
    expect(writeText).toHaveBeenCalledWith(token);
  });

  it('opens a client signed in as the account', async () => {
    const { bridge, user } = await showPage();
    const openClient = vi.spyOn(bridge, 'openClient');
    const carol = within(rowOf('carol@gmail.com'));

    await user.click(carol.getByRole('button', { name: '用 carol@gmail.com 打开客户端' }));
    const menu = screen.getByRole('menu', { name: '用 carol@gmail.com 打开客户端' });
    expect(within(menu).getAllByRole('menuitem').map((item) => item.textContent)).toEqual([
      'Antigravity 客户端切换并打开',
      'Antigravity IDE切换并打开',
    ]);
    await user.click(within(menu).getByRole('menuitem', { name: /Antigravity IDE/ }));
    await waitFor(() => {
      expect(openClient).toHaveBeenCalledWith('ide', 'carol@gmail.com');
    });
  });

  it('will not switch a client to an account whose login has expired', async () => {
    const { user } = await showPage();

    await user.click(within(rowOf('dave@gmail.com')).getByRole('button', { name: '用 dave@gmail.com 打开客户端' }));
    for (const item of screen.getAllByRole('menuitem')) expect(item).toBeDisabled();
  });

  it('says so when no client is installed', async () => {
    installBridge({
      clients: {
        classic: { installed: false, running: false, email: '', target: 'classic' },
        ide: { installed: false, running: false, email: '', target: 'ide' },
        acp: { installed: false, running: false, email: '', target: 'acp' },
      },
    });
    await useAccounts.getState().load();
    render(<AccountsPage />);
    const user = userEvent.setup();

    await user.click(within(rowOf('bob.work@gmail.com')).getByRole('button', { name: '用 bob.work@gmail.com 打开客户端' }));
    expect(screen.getByRole('menuitem', { name: '本机没有找到 Antigravity 客户端' })).toBeDisabled();
  });

  it('removes an account after confirming', async () => {
    const { user } = await showPage();

    await user.click(within(rowOf('carol@gmail.com')).getByRole('button', { name: 'carol@gmail.com 的更多操作' }));
    await user.click(screen.getByRole('menuitem', { name: '移除账号' }));
    await user.click(within(rowOf('carol@gmail.com')).getByRole('button', { name: '移除' }));

    await waitFor(() => {
      expect(screen.queryByText('carol@gmail.com')).not.toBeInTheDocument();
    });
  });
});

describe('ImportTokensDialog', () => {
  it('imports pasted tokens and lists what became of each', async () => {
    const { user } = await showPage();

    await user.click(screen.getByRole('button', { name: '导入账号' }));
    await user.click(screen.getByRole('menuitem', { name: '粘贴 RT 导入' }));
    const dialog = await screen.findByRole('dialog', { name: '通过 RT 导入账号' });
    await user.type(within(dialog).getByRole('textbox', { name: '刷新令牌' }), '1//0gGOODGOODGOOD\n1//0gdeaddeaddead');
    await user.click(within(dialog).getByRole('button', { name: '导入' }));

    const results = await within(dialog).findByRole('list', { name: '导入结果' });
    expect(within(results).getByText('imported1@gmail.com（新账号）')).toBeInTheDocument();
    expect(within(results).getByText('令牌已失效或被撤销')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('imported1@gmail.com')).toBeInTheDocument();
    });
  });
});
