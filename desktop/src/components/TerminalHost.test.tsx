import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Session, SessionStatus } from '../domain/types';
import { ManagedTerminal, registerTerminal } from '../test/fakeTerminal';
import { resetApp } from '../test/harness';
import { TerminalHost } from './TerminalHost';

vi.mock('../terminal/managed', () => import('../test/fakeTerminal'));

const status = (state: SessionStatus['state'], message = ''): SessionStatus => ({
  mode: 'auto',
  model: '',
  account: '',
  state,
  conversation_id: '',
  message,
  updated_at: 0,
});

const session = (overrides: Partial<Session> = {}): Session => ({
  id: 's1',
  title: 'demo',
  cwd: '/Users/me/demo',
  account: 'auto',
  model: '',
  status: null,
  ...overrides,
});

function terminal(): ManagedTerminal {
  const created = new ManagedTerminal({ cols: 80, rows: 24 }, { send: vi.fn(), resize: vi.fn(), openLink: vi.fn() });
  registerTerminal('s1', created);
  return created;
}

beforeEach(() => {
  resetApp();
});

describe('TerminalHost', () => {
  it('puts the session’s terminal into its place and gives it the keyboard when visible', () => {
    const shown = terminal();

    const { container } = render(<TerminalHost session={session({ status: status('running') })} active />);

    expect(shown.host).toBe(container.querySelector('.terminal-host__screen'));
    expect(shown.fits).toBeGreaterThan(0);
    expect(shown.focused).toBe(1);
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'false');
  });

  it('keeps a terminal in the background out of the way', () => {
    const hidden = terminal();

    const { container } = render(<TerminalHost session={session({ status: status('running') })} active={false} />);

    expect(hidden.host).toBeDefined();
    expect(hidden.focused).toBe(0);
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true');
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('takes the keyboard when it becomes the visible one', () => {
    const shown = terminal();
    const running = session({ status: status('running') });
    const { rerender } = render(<TerminalHost session={running} active={false} />);

    rerender(<TerminalHost session={running} active />);

    expect(shown.focused).toBe(1);
  });

  it('says what it is waiting for while a session starts', () => {
    terminal();
    const { rerender } = render(<TerminalHost session={session()} active />);
    expect(screen.getByRole('status')).toHaveTextContent('正在选择额度最充足的账号…');

    rerender(<TerminalHost session={session({ account: 'bob.work@gmail.com' })} active />);
    expect(screen.getByRole('status')).toHaveTextContent('正在使用 bob.work 启动…');
  });

  it('shows what the session reports while it changes account', () => {
    terminal();

    render(<TerminalHost session={session({ status: status('switching', '正在换到 carol…') })} active />);

    expect(screen.getByRole('status')).toHaveTextContent('正在换到 carol…');
  });

  it('shows no overlay once the session runs', () => {
    terminal();

    render(<TerminalHost session={session({ status: status('running') })} active />);

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
