import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { accountOf, useAccounts } from '../../state/accounts';
import { useUi } from '../../state/ui';
import { DialogHost } from '../DialogHost';
import { installBridge, resetApp } from '../../test/harness';
import { AddAccountDialog } from './AddAccountDialog';

async function openChooser() {
  const bridge = installBridge();
  await useAccounts.getState().load();
  useUi.getState().open({ kind: 'add-account' });
  render(<AddAccountDialog inert={false} />);
  return { bridge, user: userEvent.setup() };
}

async function openDialog() {
  const ctx = await openChooser();
  await ctx.user.click(screen.getByRole('button', { name: /浏览器登录 Google/ }));
  return ctx;
}

const codeField = () => screen.findByLabelText('授权码');

beforeEach(() => {
  resetApp();
});

describe('AddAccountDialog', () => {
  it('asks the user to choose a method first without opening the browser', async () => {
    const { bridge, user } = await openChooser();
    const start = vi.spyOn(bridge, 'startAddAccount');
    const open = vi.spyOn(bridge, 'openUrl');

    expect(screen.getByText('请先选择添加账号的方式：')).toBeInTheDocument();
    expect(start).not.toHaveBeenCalled();
    expect(open).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: /RT 令牌添加/ }));
    expect(start).not.toHaveBeenCalled();
    await user.type(screen.getByRole('textbox', { name: '刷新令牌' }), '1//0gGOODTOKEN1234567890123456');
    await user.click(screen.getByRole('button', { name: '导入' }));
    expect(await screen.findByText('imported1@gmail.com（新账号）')).toBeInTheDocument();
  });

  it('copies the sign-in link instead of opening a browser, and waits for the code', async () => {
    const { bridge, user } = await openChooser();
    const open = vi.spyOn(bridge, 'openUrl');
    await user.click(screen.getByRole('button', { name: /浏览器登录 Google/ }));

    await codeField();

    expect(open).not.toHaveBeenCalled();
    expect(await screen.findByText(/登录链接已复制/)).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(
      'https://accounts.google.com/o/oauth2/auth?mock=1',
    );
    expect(screen.getByLabelText('登录链接')).toHaveValue(
      'https://accounts.google.com/o/oauth2/auth?mock=1',
    );
    expect(screen.getByText(/不限时间/)).toBeInTheDocument();
    expect(screen.queryByText(/秒内完成/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: '确认' })).toBeDisabled();
  });

  it('keeps waiting after a rejected code and takes another one', async () => {
    const { user } = await openDialog();
    const field = await codeField();

    await user.type(field, 'used');
    await user.click(screen.getByRole('button', { name: '确认' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('授权码无效或已经用过');
    expect(screen.queryByText('没有添加成功')).not.toBeInTheDocument();
    expect(screen.getByLabelText('授权码')).toBeEnabled();

    await user.clear(screen.getByLabelText('授权码'));
    await user.type(screen.getByLabelText('授权码'), 'good');
    await user.click(screen.getByRole('button', { name: '确认' }));

    expect(await screen.findByText('已添加 new.user@gmail.com')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('has the cursor in the code field, so the pasted code lands there', async () => {
    await openDialog();

    const field = await codeField();

    await waitFor(() => {
      expect(field).toHaveFocus();
    });
  });

  it('shows at once that the code is being checked', async () => {
    const { bridge, user } = await openDialog();
    // The check never ends here, so how long the test machine takes cannot end it first.
    vi.spyOn(bridge, 'submitAuthCode').mockResolvedValue(undefined);
    await user.type(await codeField(), '4/0AbCdEf');

    await user.click(screen.getByRole('button', { name: '确认' }));

    expect(screen.getByRole('button', { name: '验证中…' })).toBeDisabled();
    expect(screen.getByLabelText('授权码')).toBeDisabled();
    expect(screen.getByText('正在验证授权码，通常几秒钟就好。')).toBeInTheDocument();
    expect(screen.queryByText(/秒内完成/)).not.toBeInTheDocument();
  });

  it('adds the account once the code is accepted, and shows it in the list', async () => {
    const { user } = await openDialog();

    await user.type(await codeField(), '4/0AbCdEf');
    await user.click(screen.getByRole('button', { name: '确认' }));

    expect(await screen.findByText('已添加 new.user@gmail.com')).toBeInTheDocument();
    expect(screen.getByText('它已加入自动轮换，可以在「账号管理」里调整。')).toBeInTheDocument();
    await waitFor(() => {
      expect(accountOf(useAccounts.getState().snapshot, 'new.user@gmail.com')).toBeDefined();
    });

    await user.click(screen.getByRole('button', { name: '完成' }));
    expect(useUi.getState().dialogs).toEqual([]);
  });

  it('says what went wrong and tries again from the start on request', async () => {
    const { user } = await openDialog();

    await user.type(await codeField(), 'bad');
    await user.click(screen.getByRole('button', { name: '确认' }));

    expect(await screen.findByText('没有添加成功')).toBeInTheDocument();
    expect(screen.getByText('授权没有完成，请重新添加')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '重试' }));
    expect(screen.getByText('正在准备…')).toBeInTheDocument();

    await user.type(await codeField(), 'good');
    await user.click(screen.getByRole('button', { name: '确认' }));
    expect(await screen.findByText('已添加 new.user@gmail.com')).toBeInTheDocument();
  });

  describe('when the clipboard refuses the automatic copy', () => {
    const LINK = 'https://accounts.google.com/o/oauth2/auth?mock=1';

    async function openRefused() {
      const bridge = installBridge();
      const writeText = vi
        .spyOn(navigator.clipboard, 'writeText')
        .mockRejectedValueOnce(new Error('not allowed'));
      const open = vi.spyOn(bridge, 'openUrl');
      const user = userEvent.setup();
      render(<AddAccountDialog inert={false} />);
      await user.click(screen.getByRole('button', { name: /浏览器登录 Google/ }));
      return { open, writeText, user };
    }

    it('asks for a manual copy, shows the link, and still takes the code', async () => {
      const { open } = await openRefused();

      expect(await screen.findByLabelText('登录链接')).toHaveValue(LINK);
      expect(screen.getByText(/请复制下面的登录链接/)).toBeInTheDocument();
      expect(screen.queryByText(/登录链接已复制/)).not.toBeInTheDocument();
      expect(screen.getByLabelText('授权码')).toBeInTheDocument();
      expect(open).not.toHaveBeenCalled();
    });

    it('copies the link on request', async () => {
      const { user } = await openRefused();

      await user.click(await screen.findByRole('button', { name: '复制链接' }));

      expect(await navigator.clipboard.readText()).toBe(LINK);
      expect(useUi.getState().toasts.map((toast) => toast.message)).toContain('已复制链接');
      expect(await screen.findByText(/登录链接已复制/)).toBeInTheDocument();
    });
  });

  describe('inside the dialog stack', () => {
    async function openStacked() {
      const bridge = installBridge();
      useUi.getState().open({ kind: 'add-account' });
      render(<DialogHost />);
      const user = userEvent.setup();
      await user.click(screen.getByRole('button', { name: /浏览器登录 Google/ }));
      return { bridge, user, cancel: vi.spyOn(bridge, 'cancelAddAccount') };
    }

    it('gives up the attempt when the user cancels', async () => {
      const { user, cancel } = await openStacked();
      await codeField();

      await user.click(screen.getByRole('button', { name: '取消' }));

      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(cancel).toHaveBeenCalledTimes(1);
    });

    it('does not cancel anything once the account is added', async () => {
      const { user, cancel } = await openStacked();
      await user.type(await codeField(), 'good');
      await user.click(screen.getByRole('button', { name: '确认' }));
      await screen.findByText('已添加 new.user@gmail.com');

      await user.click(screen.getByRole('button', { name: '完成' }));

      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      expect(cancel).not.toHaveBeenCalled();
    });
  });

  it('reports a failure to start right away', async () => {
    const bridge = installBridge();
    vi.spyOn(bridge, 'startAddAccount').mockRejectedValueOnce(new Error('找不到核心程序'));
    const user = userEvent.setup();

    render(<AddAccountDialog inert={false} />);
    await user.click(screen.getByRole('button', { name: /浏览器登录 Google/ }));

    expect(await screen.findByText('找不到核心程序')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '重试' })).toBeInTheDocument();
  });

  it('switches to RT tab, cancels OAuth, and imports accounts by refresh token', async () => {
    const { bridge, user } = await openDialog();
    const cancel = vi.spyOn(bridge, 'cancelAddAccount');
    await codeField();

    await user.click(screen.getByRole('tab', { name: 'RT 添加' }));
    expect(cancel).toHaveBeenCalledTimes(1);

    await user.type(screen.getByRole('textbox', { name: '刷新令牌' }), '1//0gGOODTOKEN1234567890123456');
    await user.click(screen.getByRole('button', { name: '导入' }));

    expect(await screen.findByText('imported1@gmail.com（新账号）')).toBeInTheDocument();
    await waitFor(() => {
      expect(accountOf(useAccounts.getState().snapshot, 'imported1@gmail.com')).toBeDefined();
    });
  });
});
