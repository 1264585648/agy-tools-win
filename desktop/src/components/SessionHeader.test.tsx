import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Session } from '../domain/types';
import { useAccounts } from '../state/accounts';
import { useSessions } from '../state/sessions';
import { installBridge, resetApp } from '../test/harness';
import { SessionHeader } from './SessionHeader';

vi.mock('../terminal/managed', () => import('../test/fakeTerminal'));

function makeSession(overrides: Partial<Session> = {}): Session {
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

describe('SessionHeader', () => {
  it('reconnects an idle session with the same account mode, model, and conversation_id', async () => {
    const bridge = installBridge();
    await useAccounts.getState().load();
    const session = makeSession();
    useSessions.setState({ sessions: [session], activeId: session.id });
    const createSpy = vi.spyOn(bridge, 'createSession');
    const user = userEvent.setup();

    render(<SessionHeader session={session} />);
    await user.click(screen.getByRole('button', { name: '重连当前会话' }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          account: 'auto',
          model: 'gemini-4-neon-high',
          cwd: '/Users/me/demo',
          resume: 'conv-42',
        }),
        expect.any(Function),
      );
    });
    expect(bridge.controls.closed).toContain('s-1');
  });

  it('hides the reconnect button before conversation starts or while busy', () => {
    const noConv = makeSession({
      status: {
        mode: 'auto',
        model: '',
        account: 'alice@gmail.com',
        state: 'starting',
        conversation_id: '',
        title: '',
        activity: 'idle',
        message: '',
        updated_at: 0,
      },
    });
    const { rerender } = render(<SessionHeader session={noConv} />);
    expect(screen.queryByRole('button', { name: '重连当前会话' })).not.toBeInTheDocument();

    const busyBase = makeSession();
    const busy = makeSession({
      status: busyBase.status ? { ...busyBase.status, activity: 'busy' } : undefined,
    });
    rerender(<SessionHeader session={busy} />);
    expect(screen.queryByRole('button', { name: '重连当前会话' })).not.toBeInTheDocument();
  });
});
