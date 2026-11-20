import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { MockBridge } from '../../bridge/mock';
import { account, sampleSnapshot } from '../../bridge/mock-data';
import { AUTO } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { saveLaunch } from '../../state/prefs';
import { useSessions } from '../../state/sessions';
import { useUi } from '../../state/ui';
import type { SessionPreset } from '../../state/ui';
import { installBridge, resetApp } from '../../test/harness';
import { NewSessionDialog } from './NewSessionDialog';

vi.mock('../../terminal/managed', () => import('../../test/fakeTerminal'));

async function prepare(options?: Parameters<typeof installBridge>[0]) {
  const bridge = installBridge(options);
  await useAccounts.getState().load();
  await useAccounts.getState().loadModels();
  useUi.getState().setHome('/Users/me');
  return bridge;
}

function show(bridge: MockBridge, preset?: SessionPreset) {
  useUi.getState().open({ kind: 'new-session', preset });
  render(<NewSessionDialog preset={preset} inert={false} />);
  return { bridge, user: userEvent.setup(), create: vi.spyOn(bridge, 'createSession') };
}

async function openDialog(preset?: SessionPreset, options?: Parameters<typeof installBridge>[0]) {
  return show(await prepare(options), preset);
}

const radio = (email: string) => screen.getByRole('radio', { name: new RegExp(email.replaceAll('.', '\\.')) });
const start = () => screen.getByRole('button', { name: '开始会话' });

beforeEach(() => {
  resetApp();
});

describe('NewSessionDialog', () => {
  it('starts an auto-rotating session in the home folder by default', async () => {
    const { user, create } = await openDialog();

    expect(screen.getByRole('radio', { name: /自动轮换/ })).toBeChecked();
    expect(screen.getByRole('textbox', { name: '工作目录' })).toHaveValue('/Users/me');
    await user.click(start());

    await waitFor(() => {
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({ account: 'auto', model: '', cwd: '/Users/me', resume: '' }),
        expect.any(Function),
      );
    });
    expect(useUi.getState().dialogs).toEqual([]);
    expect(useSessions.getState().sessions).toHaveLength(1);
  });

  it('pins the session to the account chosen and says what that means', async () => {
    const { user, create } = await openDialog();

    await user.click(radio('bob.work@gmail.com'));
    expect(screen.getByText(/这个会话只使用 bob\.work/)).toBeInTheDocument();
    await user.click(start());

    await waitFor(() => {
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({ account: 'bob.work@gmail.com' }),
        expect.any(Function),
      );
    });
  });

  it('does not offer an account that has to sign in again', async () => {
    await openDialog();

    expect(radio('dave@gmail.com')).toBeDisabled();
    expect(screen.getByText('需要重新登录')).toBeInTheDocument();
  });

  it('does not offer an account whose region Google refuses, and says so', async () => {
    const snapshot = sampleSnapshot();
    snapshot.accounts.push(account('erin@gmail.com', { quota: { state: 'unsupported_region' } }));
    await openDialog(undefined, { snapshot });

    expect(radio('erin@gmail.com')).toBeDisabled();
    expect(screen.getByText('地区受限')).toBeInTheDocument();
  });

  it('moves between accounts with the arrow keys, skipping the ones it cannot use', async () => {
    const { user } = await openDialog();
    screen.getByRole('radio', { name: /自动轮换/ }).focus();

    await user.keyboard('{ArrowDown}');
    expect(radio('alice@gmail.com')).toBeChecked();
    await user.keyboard('{ArrowUp}{ArrowUp}');
    expect(radio('carol@gmail.com')).toBeChecked();
    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('radio', { name: /自动轮换/ })).toBeChecked();
  });

  it('shows the quota of the model’s family, and the lowest of all for the default model', async () => {
    const { user } = await openDialog();
    expect(radio('bob.work@gmail.com')).toHaveTextContent('12%');
    expect(screen.getByText(/选「默认模型」时/)).toBeInTheDocument();

    await user.selectOptions(screen.getByRole('combobox', { name: '模型' }), 'claude-sonnet-4-6');

    expect(radio('bob.work@gmail.com')).toHaveTextContent('54%');
    expect(screen.queryByText(/选「默认模型」时/)).not.toBeInTheDocument();
  });

  it('says which models share the quota of the one chosen, and nothing for the default', async () => {
    const { user } = await openDialog();
    const choose = (id: string) => user.selectOptions(screen.getByRole('combobox', { name: '模型' }), id);
    expect(screen.queryByText(/共用额度的模型/)).not.toBeInTheDocument();

    // Auto rotation starts on alice, so these are the models agy lists for alice.
    await choose('claude-opus-4-6-thinking');
    expect(
      screen.getByText('共用额度的模型：Claude Opus 5.5、Claude Sonnet 5.5、GPT-OSS 120B'),
    ).toBeInTheDocument();
    await choose('gemini-3.8-flash-low');
    expect(
      screen.getByText('共用额度的模型：Gemini 4 Neon、Gemini 4 Hydrogen、Orchestrator (Neon)、Gemini 3.8 Flash'),
    ).toBeInTheDocument();
    await choose('');
    expect(screen.queryByText(/共用额度的模型/)).not.toBeInTheDocument();
  });

  it('lists the models of the account chosen, never a pool of every account’s', async () => {
    const { user } = await openDialog();
    await user.selectOptions(screen.getByRole('combobox', { name: '模型' }), 'gemini-3.8-flash-low');

    await user.click(radio('bob.work@gmail.com'));
    expect(screen.getByText('共用额度的模型：Gemini 3.8 Flash')).toBeInTheDocument();
    await user.click(radio('alice@gmail.com'));
    expect(screen.getByText(/共用额度的模型：Gemini 4 Neon/)).toBeInTheDocument();
  });

  it('does not guess the shared models before agy has named them', async () => {
    const unlisted = { slot_email: null, accounts: [account('alice@gmail.com', { quota: { state: 'ok' } })] };
    const { user } = await openDialog(undefined, { snapshot: unlisted });

    await user.selectOptions(screen.getByRole('combobox', { name: '模型' }), 'claude-sonnet-4-6');

    expect(screen.queryByText(/共用额度的模型/)).not.toBeInTheDocument();
  });

  it('tells which accounts can use Gemini 4 where one is picked, and claims nothing it does not know', async () => {
    await openDialog();

    expect(radio('alice@gmail.com')).toHaveTextContent('支持 Gemini 4');
    expect(radio('bob.work@gmail.com')).toHaveTextContent('无 Gemini 4');
    expect(radio('dave@gmail.com')).not.toHaveTextContent('Gemini 4');
  });

  it('reads ~ as the home folder', async () => {
    const { user, create } = await openDialog();

    const folder = screen.getByRole('textbox', { name: '工作目录' });
    await user.clear(folder);
    await user.type(folder, '~/code/demo');
    await user.click(start());

    await waitFor(() => {
      expect(create).toHaveBeenCalledWith(expect.objectContaining({ cwd: '/Users/me/code/demo' }), expect.any(Function));
    });
  });

  it('fills in the folder picked in the system dialog', async () => {
    const { user } = await openDialog();

    await user.click(screen.getByRole('button', { name: '选择…' }));

    await waitFor(() => {
      expect(screen.getByRole('textbox', { name: '工作目录' })).toHaveValue('/Users/me/projects/picked-folder');
    });
  });

  it('fills in a recently used folder without starting the session', async () => {
    saveLaunch({ cwd: '/Users/me/older', account: AUTO, model: '' });
    saveLaunch({ cwd: '/Users/me/work', account: AUTO, model: '' });
    const { user, create } = await openDialog();

    await user.click(screen.getByRole('button', { name: /older/ }));

    expect(screen.getByRole('textbox', { name: '工作目录' })).toHaveValue('/Users/me/older');
    expect(start()).toBeEnabled();
    expect(create).not.toHaveBeenCalled();
  });

  it('starts from what was chosen last time', async () => {
    saveLaunch({ cwd: '/Users/me/work', account: 'bob.work@gmail.com', model: 'claude-sonnet-4-6' });

    await openDialog();

    expect(screen.getByRole('textbox', { name: '工作目录' })).toHaveValue('/Users/me/work');
    expect(radio('bob.work@gmail.com')).toBeChecked();
    expect(screen.getByRole('combobox', { name: '模型' })).toHaveValue('claude-sonnet-4-6');
  });

  it('offers the account with the most left when the one chosen last time cannot be used any more', async () => {
    saveLaunch({ cwd: '/Users/me/work', account: 'dave@gmail.com', model: '' });

    await openDialog();

    expect(radio('alice@gmail.com')).toBeChecked();
  });

  it('stays open and can be tried again when the session does not start', async () => {
    const { user } = await openDialog();
    const folder = screen.getByRole('textbox', { name: '工作目录' });
    await user.clear(folder);
    await user.type(folder, '/missing');

    await user.click(start());

    await waitFor(() => {
      expect(useUi.getState().toasts.map((toast) => toast.message)).toEqual(['找不到工作目录']);
    });
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(start()).toBeEnabled();
  });

  it('cannot start without a folder', async () => {
    const { user } = await openDialog();

    await user.clear(screen.getByRole('textbox', { name: '工作目录' }));

    expect(start()).toBeDisabled();
  });

  it('asks for an account first when there are none', async () => {
    const { user } = await openDialog(undefined, { snapshot: { ...sampleSnapshot(), accounts: [] } });

    expect(start()).toBeDisabled();
    await user.click(screen.getByRole('button', { name: '添加账号' }));

    expect(useUi.getState().dialogs.map((dialog) => dialog.kind)).toEqual(['new-session', 'add-account']);
  });

  describe('continuing a conversation on another account', () => {
    async function openResume() {
      const bridge = await prepare();
      const replaced = await useSessions
        .getState()
        .start({ account: 'bob.work@gmail.com', model: 'claude-sonnet-4-6', cwd: '/Users/me/demo' });
      const preset = {
        cwd: '/Users/me/demo',
        model: 'claude-sonnet-4-6',
        resume: { conversationId: 'conv-9', replaces: replaced },
      };
      return { ...show(bridge, preset), replaced };
    }

    it('keeps the folder and model, offers another account and replaces the old session', async () => {
      const { user, create, replaced } = await openResume();

      expect(screen.getByRole('dialog', { name: '换个账号继续' })).toBeInTheDocument();
      expect(screen.getByRole('textbox', { name: '工作目录' })).toHaveAttribute('readonly');
      expect(screen.getByRole('combobox', { name: '模型' })).toBeDisabled();
      expect(radio('bob.work@gmail.com')).not.toBeChecked();
      expect(radio('alice@gmail.com')).toBeChecked();

      await user.click(screen.getByRole('button', { name: '继续对话' }));

      await waitFor(() => {
        expect(create).toHaveBeenCalledWith(
          expect.objectContaining({ resume: 'conv-9', cwd: '/Users/me/demo', model: 'claude-sonnet-4-6' }),
          expect.any(Function),
        );
      });
      await waitFor(() => {
        expect(useSessions.getState().sessions.some((session) => session.id === replaced)).toBe(false);
      });
      expect(useSessions.getState().sessions).toHaveLength(1);
    });
  });
});
