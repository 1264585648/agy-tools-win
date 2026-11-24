import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { installBridge, resetApp } from '../test/harness';
import { TrayPopover } from './TrayPopover';

beforeEach(() => {
  resetApp();
});

describe('TrayPopover', () => {
  it('renders active slot, tiers, dual quota windows, and sane freshness', async () => {
    installBridge();

    render(<TrayPopover />);

    await waitFor(() => {
      expect(screen.getByText('槽位：alice')).toBeInTheDocument();
    });
    expect(screen.getByText('当前槽位')).toBeInTheDocument();
    expect(screen.getByText('Ultra')).toBeInTheDocument();
    expect(screen.getAllByText('Pro')).toHaveLength(2);
    expect(screen.queryByText('地区可用')).not.toBeInTheDocument();
    expect(screen.queryByText(/IP:/)).not.toBeInTheDocument();
    expect(screen.getByText('支持 Gemini 4')).toBeInTheDocument();
    expect(screen.getByText('78%')).toBeInTheDocument();
    expect(screen.getByText('92%')).toBeInTheDocument();
    expect(screen.getByText('需要重新登录')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '去重登' })).toBeInTheDocument();
    expect(screen.queryByText(/\d{5,} 天前/)).not.toBeInTheDocument();
  });

  it('allows collapsing and expanding account cards with compact summary', async () => {
    installBridge();
    const user = userEvent.setup();

    render(<TrayPopover />);
    await waitFor(() => {
      expect(screen.getByText('槽位：alice')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: '收起 alice' }));
    expect(screen.getByText('G 78% · C 100%')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '展开 alice' }));
    expect(screen.queryByText('G 78% · C 100%')).not.toBeInTheDocument();
  });
});
