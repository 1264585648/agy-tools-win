import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { sampleSnapshot } from '../../bridge/mock-data';
import type { DiscoveredAccount } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { useUi } from '../../state/ui';
import { installBridge, resetApp } from '../../test/harness';
import { AccountsDialog } from './AccountsDialog';

const found = (email: string, overrides: Partial<DiscoveredAccount> = {}): DiscoveredAccount => ({
  email,
  status: 'new',
  reason: '',
  tier: 'PRO',
  sources: ['Antigravity Tools'],
  locations: [`C:/Users/me/.antigravity_tools/accounts/${email}.json`],
  ...overrides,
});

const discovered = [
  found('alice@gmail.com'),
  found('erin@gmail.com', { sources: ['Antigravity Tools', 'agy 当前登录'] }),
  found('frank@gmail.com', { tier: 'ULTRA' }),
  found('mallory@gmail.com', { status: 'blocked', reason: '账号已被封禁或停用' }),
];

async function openDialog() {
  installBridge({ snapshot: sampleSnapshot(), discovered });
  await useAccounts.getState().load();
  render(<AccountsDialog inert={false} />);
  const section = await screen.findByRole('region', { name: '本机发现的账号' });
  return { section, user: userEvent.setup() };
}

const row = (section: HTMLElement, email: string): HTMLElement => {
  const item = within(section).getByText(email).closest('li');
  if (!item) throw new Error(`no row for ${email}`);
  return item;
};

const pooled = () => useAccounts.getState().snapshot?.accounts.map((account) => account.email);

beforeEach(() => {
  resetApp();
});

describe('DiscoveredAccounts', () => {
  it('offers new accounts, explains blocked ones and hides those already here', async () => {
    const { section } = await openDialog();

    expect(within(section).getByText('在本机发现 2 个可导入的账号')).toBeInTheDocument();
    expect(within(section).queryByText('alice@gmail.com')).not.toBeInTheDocument();
    expect(within(row(section, 'erin@gmail.com')).getByText('来自 Antigravity Tools、agy 当前登录'))
      .toBeInTheDocument();
    const blocked = row(section, 'mallory@gmail.com');
    expect(within(blocked).getByText('账号已被封禁或停用')).toBeInTheDocument();
    expect(within(blocked).queryByRole('button', { name: '导入' })).not.toBeInTheDocument();
  });

  it('imports one account and stops offering it', async () => {
    const { section, user } = await openDialog();

    await user.click(within(row(section, 'frank@gmail.com')).getByRole('button', { name: '导入' }));

    await waitFor(() => {
      expect(pooled()).toContain('frank@gmail.com');
    });
    expect(pooled()).not.toContain('erin@gmail.com');
    expect(useUi.getState().toasts.map((toast) => toast.message)).toContain('已导入 1 个账号');
    expect(within(section).getByText('在本机发现 1 个可导入的账号')).toBeInTheDocument();
  });

  it('imports everything new at once', async () => {
    const { section, user } = await openDialog();

    await user.click(within(section).getByRole('button', { name: '全部导入' }));

    await waitFor(() => {
      expect(pooled()).toEqual(expect.arrayContaining(['erin@gmail.com', 'frank@gmail.com']));
    });
    expect(pooled()).not.toContain('mallory@gmail.com');
  });
});
