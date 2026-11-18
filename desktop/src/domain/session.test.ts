import { describe, expect, it } from 'vitest';
import { currentAccount, modeLabel, phaseOf } from './session';
import type { Session, SessionStatus } from './types';

function session(overrides: Partial<Session> = {}): Session {
  return { id: 's1', title: 'blog', cwd: '/w/blog', account: 'auto', model: '', status: null, ...overrides };
}

function status(state: SessionStatus['state'], account = ''): SessionStatus {
  return { mode: 'auto', model: '', account, state, conversation_id: '', message: '', updated_at: 0 };
}

describe('phaseOf', () => {
  it('follows the reported state, starting before any report', () => {
    expect(phaseOf(session())).toBe('starting');
    expect(phaseOf(session({ status: status('running') }))).toBe('running');
    expect(phaseOf(session({ status: status('exhausted') }))).toBe('exhausted');
  });

  it('is ended once the process has exited, unless it failed to start', () => {
    expect(phaseOf(session({ status: status('running'), exitCode: 0 }))).toBe('ended');
    expect(phaseOf(session({ exitCode: null }))).toBe('ended');
    expect(phaseOf(session({ status: status('failed'), exitCode: 2 }))).toBe('failed');
  });
});

describe('currentAccount', () => {
  it('prefers what the session reports', () => {
    expect(currentAccount(session({ status: status('running', 'b@x.com') }))).toBe('b@x.com');
  });

  it('falls back to the pinned account, and is empty for rotation that has not chosen', () => {
    expect(currentAccount(session({ account: 'a@x.com' }))).toBe('a@x.com');
    expect(currentAccount(session())).toBe('');
  });
});

describe('modeLabel', () => {
  it('names the two ways of running', () => {
    expect(modeLabel(session())).toBe('自动轮换');
    expect(modeLabel(session({ account: 'a@x.com' }))).toBe('固定账号');
  });
});
