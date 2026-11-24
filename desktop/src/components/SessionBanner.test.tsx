import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Session } from '../domain/types';
import { useAccounts } from '../state/accounts';
import { useSessions } from '../state/sessions';
import { installBridge, resetApp } from '../test/harness';
import { SessionBanner } from './SessionBanner';

vi.mock('../terminal/managed', () => import('../test/fakeTerminal'));

function runningSession(overrides: Partial<Session> = {}): Session {
  return {
    id: 's-1',
    title: 'demo',
    cwd: '/Users/me/demo',
    account: 'auto',
    model: 'gemini-4-neon-high',
    status: {
      mode: 'auto',
      model: 'gemini-4-neon-high',
      account: 'alice@gmail.com',
      state: 'running',
      conversation_id: 'conv-42',
      title: 'demo',
      activity: 'idle',
      message: '',
      updated_at: Date.now() / 1000,
    },
    ...overrides,
  };
}

beforeEach(() => {
  resetApp();
});

describe('SessionBanner connectionProblem', () => {
  it('stays hidden for healthy running sessions', () => {
    const { container } = render(<SessionBanner session={runningSession()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('shows reconnect banner on auth/network failure and lets user reconnect or dismiss', async () => {
    const bridge = installBridge();
    await useAccounts.getState().load();
    const session = runningSession({ connectionProblem: 'auth' });
    useSessions.setState({ sessions: [session], activeId: session.id });
    const createSpy = vi.spyOn(bridge, 'createSession');
    const user = userEvent.setup();

    render(<SessionBanner session={session} />);
    expect(screen.getByText(/401/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '重连恢复' }));
    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({ resume: 'conv-42' }),
        expect.any(Function),
      );
    });
  });

  it('clears the banner when dismissed', async () => {
    installBridge();
    const session = runningSession({ connectionProblem: 'network' });
    useSessions.setState({ sessions: [session], activeId: session.id });
    const user = userEvent.setup();

    render(<SessionBanner session={session} />);
    expect(screen.getByText(/Eligibility Check/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '忽略' }));
    expect(useSessions.getState().sessions[0]?.connectionProblem).toBeUndefined();
  });
});
