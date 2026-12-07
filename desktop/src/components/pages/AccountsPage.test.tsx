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
    await user.click(screen.getByRole('button', { name: '全部' }));

    await user.selectOptions(screen.getByRole('combobox', { name: '筛选会员等级' }), 'ultra');
    expect(emailsShown()).toEqual(['alice@gmail.com']);
    await user.selectOptions(screen.getByRole('combobox', { name: '筛选会员等级' }), 'pro');
    expect(emailsShown()).toEqual(['bob.work@gmail.com', 'dave@gmail.com']);
    await user.selectOptions(screen.getByRole('combobox', { name: '筛选会员等级' }), 'free');
    expect(emailsShown()).toEqual(['carol@gmail.com']);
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
    const trigger = within(rowOf('bob.work@gmail.com')).getByRole('button', { name: 'bob.work@gmail.com 的更多切换方式' });

    await user.click(trigger);
    expect(screen.getByRole('menuitem', { name: '切换并打开 Antigravity 客户端' })).toHaveFocus();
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
    await user.click(within(dialog).getByRole('button', { name: '复制 RT' }));
    expect(writeText).toHaveBeenCalledWith(token);
    await user.click(within(dialog).getByRole('button', { name: '复制 JSON' }));
    expect(writeText).toHaveBeenLastCalledWith(
      JSON.stringify([{ email: 'bob.work@gmail.com', refresh_token: token }], null, 2),
    );
  });

  it('copies selected or all RTs as lines or full JSON from toolbar', async () => {
    const { user } = await showPage();
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });

    await user.click(screen.getByRole('checkbox', { name: '选择 alice@gmail.com' }));
    await user.click(screen.getByRole('checkbox', { name: '选择 carol@gmail.com' }));
    await user.click(screen.getByRole('button', { name: '复制所选 RT' }));
    await user.click(screen.getByRole('menuitem', { name: '复制 RT（每行一个）' }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith(
        `${mockToken('alice@gmail.com')}\n${mockToken('carol@gmail.com')}`,
      );
    });

    await user.click(screen.getByRole('button', { name: '复制所选 RT' }));
    await user.click(screen.getByRole('menuitem', { name: '复制完整 JSON' }));
    await waitFor(() => {
      expect(writeText).toHaveBeenLastCalledWith(
        JSON.stringify(
          [
            { email: 'alice@gmail.com', refresh_token: mockToken('alice@gmail.com') },
            { email: 'carol@gmail.com', refresh_token: mockToken('carol@gmail.com') },
          ],
          null,
          2,
        ),
      );
    });
  });

  it('switches with one click and marks the account in use', async () => {
    const { bridge, user } = await showPage();
    const openClient = vi.spyOn(bridge, 'openClient');

    const alice = rowOf('alice@gmail.com');
    expect(alice).toHaveAttribute('aria-current', 'true');
    expect(within(alice).getByText('使用中')).toBeInTheDocument();
    expect(within(alice).queryByRole('button', { name: '切换到 alice@gmail.com' })).not.toBeInTheDocument();

    await user.click(within(rowOf('carol@gmail.com')).getByRole('button', { name: '切换到 carol@gmail.com' }));
    await waitFor(() => {
      expect(openClient).toHaveBeenCalledWith('classic', 'carol@gmail.com', true);
    });
    await waitFor(() => {
      expect(rowOf('carol@gmail.com')).toHaveAttribute('aria-current', 'true');
    });
  });

  it('offers the other clients and switching without opening', async () => {
    const { bridge, user } = await showPage();
    const openClient = vi.spyOn(bridge, 'openClient');

    await user.click(within(rowOf('carol@gmail.com')).getByRole('button', { name: 'carol@gmail.com 的更多切换方式' }));
    const menu = screen.getByRole('menu', { name: 'carol@gmail.com 的更多切换方式' });
    expect(within(menu).getAllByRole('menuitem').map((item) => item.textContent)).toEqual([
      '切换并打开 Antigravity 客户端',
      '只切换 Antigravity 客户端，不打开',
      '切换并打开 Antigravity IDE',
      '只切换 Antigravity IDE，不打开',
    ]);
    await user.click(within(menu).getByRole('menuitem', { name: '只切换 Antigravity IDE，不打开' }));
    await waitFor(() => {
      expect(openClient).toHaveBeenCalledWith('ide', 'carol@gmail.com', false);
    });
  });

  it('will not switch a client to an account whose login has expired', async () => {
    const { user } = await showPage();
    const dave = within(rowOf('dave@gmail.com'));

    expect(dave.getByRole('button', { name: '切换到 dave@gmail.com' })).toBeDisabled();
    await user.click(dave.getByRole('button', { name: 'dave@gmail.com 的更多切换方式' }));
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
    const bob = within(rowOf('bob.work@gmail.com'));

    expect(bob.getByRole('button', { name: '切换到 bob.work@gmail.com' })).toBeDisabled();
    await user.click(bob.getByRole('button', { name: 'bob.work@gmail.com 的更多切换方式' }));
    expect(screen.getByRole('menuitem', { name: '本机没有找到 Antigravity 客户端' })).toBeDisabled();
  });

  it('sorts by what is left', async () => {
    const { user } = await showPage();

    await user.selectOptions(screen.getByRole('combobox', { name: '排序' }), 'gemini');
    expect(emailsShown()).toEqual(['carol@gmail.com', 'alice@gmail.com', 'bob.work@gmail.com', 'dave@gmail.com']);
    await user.selectOptions(screen.getByRole('combobox', { name: '排序' }), 'email');
    expect(emailsShown()).toEqual(['alice@gmail.com', 'bob.work@gmail.com', 'carol@gmail.com', 'dave@gmail.com']);
  });

  it('tags an account and finds it by tag', async () => {
    const { user } = await showPage();

    await user.click(within(rowOf('carol@gmail.com')).getByRole('button', { name: 'carol@gmail.com 的更多操作' }));
    await user.click(screen.getByRole('menuitem', { name: '编辑标签与备注' }));
    const dialog = await screen.findByRole('dialog', { name: '标签与备注' });
    await user.type(within(dialog).getByRole('textbox', { name: '标签' }), '备用，测试 中');
    await user.type(within(dialog).getByRole('textbox', { name: '备注' }), '月底到期');
    await user.click(within(dialog).getByRole('button', { name: '保存' }));

    await waitFor(() => {
      expect(within(rowOf('carol@gmail.com')).getByText('备用')).toBeInTheDocument();
    });
    expect(within(rowOf('carol@gmail.com')).getByText('月底到期')).toBeInTheDocument();
    await user.type(screen.getByRole('searchbox', { name: '搜索邮箱' }), '测试 中');
    expect(emailsShown()).toEqual(['carol@gmail.com']);
  });

  it('removes several accounts at once after confirming', async () => {
    const { user } = await showPage();

    await user.click(screen.getByRole('checkbox', { name: '选择 carol@gmail.com' }));
    await user.click(screen.getByRole('checkbox', { name: '选择 dave@gmail.com' }));
    await user.click(screen.getByRole('button', { name: '移除所选' }));
    const dialog = await screen.findByRole('dialog', { name: '移除 2 个账号？' });
    await user.click(within(dialog).getByRole('button', { name: '移除' }));

    await waitFor(() => {
      expect(emailsShown()).toEqual(['alice@gmail.com', 'bob.work@gmail.com']);
    });
    expect(screen.queryByRole('button', { name: '移除所选' })).not.toBeInTheDocument();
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
  it('opens Google country page from region column and shows recorded Policy country', async () => {
    const { bridge, user } = await showPage();
    const open = vi.spyOn(bridge, 'openUrl');

    const regionBtn = within(rowOf('alice@gmail.com')).getByRole('button', {
      name: /查看 alice@gmail\.com 所属地区/,
    });
    expect(regionBtn).toHaveTextContent('可用 · 查归属地');
    await user.click(regionBtn);
    expect(open).toHaveBeenCalledWith(expect.stringContaining('country-association-form'));
    expect(open).toHaveBeenCalledWith(expect.stringContaining('authuser=alice%40gmail.com'));

    // Record Policy country via AccountMetaDialog and search by it.
    await user.click(within(rowOf('carol@gmail.com')).getByRole('button', { name: 'carol@gmail.com 的更多操作' }));
    await user.click(screen.getByRole('menuitem', { name: '编辑标签与备注' }));
    const dialog = await screen.findByRole('dialog', { name: '标签与备注' });
    await user.click(within(dialog).getByRole('button', { name: '日本 (JP)' }));
    await user.click(within(dialog).getByRole('button', { name: '保存' }));

    await waitFor(() => {
      expect(within(rowOf('carol@gmail.com')).getByText(/JP/)).toBeInTheDocument();
    });
    await user.type(screen.getByRole('searchbox', { name: '搜索邮箱' }), 'JP');
    expect(emailsShown()).toEqual(['carol@gmail.com']);
  });
});

describe('ImportTokensDialog', () => {
  it('imports pasted tokens and lists what became of each', async () => {
    const { user } = await showPage();

    await user.click(screen.getByRole('button', { name: '导入账号' }));
    await user.click(screen.getByRole('menuitem', { name: '批量导入 RT（粘贴 / 文件）' }));
    const dialog = await screen.findByRole('dialog', { name: '通过 RT 批量导入账号' });
    await user.type(within(dialog).getByRole('textbox', { name: '刷新令牌' }), '1//0gGOODGOODGOOD\n1//0gdeaddeaddead');
    await user.click(within(dialog).getByRole('button', { name: '导入' }));

    const results = await within(dialog).findByRole('list', { name: '导入结果' });
    expect(within(results).getByText('imported1@gmail.com（新账号）')).toBeInTheDocument();
    expect(within(results).getByText('令牌已失效或被撤销')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('imported1@gmail.com')).toBeInTheDocument();
    });
  });

  it('loads refresh tokens from a selected JSON file', async () => {
    const { user } = await showPage();

    await user.click(screen.getByRole('button', { name: '导入账号' }));
    await user.click(screen.getByRole('menuitem', { name: '批量导入 RT（粘贴 / 文件）' }));
    const dialog = await screen.findByRole('dialog', { name: '通过 RT 批量导入账号' });
    const file = new File(
      [JSON.stringify([{ email: 'x@gmail.com', refresh_token: '1//0gFILETOKEN1234567890123456' }])],
      'accounts.json',
      { type: 'application/json' },
    );
    const input = within(dialog).getByLabelText('选择导入文件');
    await user.upload(input, file);

    await waitFor(() => {
      expect(within(dialog).getByText('已识别 1 个 RT')).toBeInTheDocument();
    });
  });
});
