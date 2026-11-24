import { describe, expect, it } from 'vitest';
import {
  currentAccount,
  detectConnectionProblem,
  displayStateOf,
  modeLabel,
  phaseOf,
  sessionTitle,
  statePresentation,
} from './session';
import type { Session, SessionStatus } from './types';

function session(overrides: Partial<Session> = {}): Session {
  return { id: 's1', title: 'blog', cwd: '/w/blog', account: 'auto', model: '', status: null, ...overrides };
}

function status(
  state: SessionStatus['state'],
  account = '',
  extra: Partial<SessionStatus> = {},
): SessionStatus {
  return { mode: 'auto', model: '', account, state, conversation_id: '', message: '', updated_at: 0, ...extra };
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

describe('displayStateOf and statePresentation', () => {
  it('distinguishes busy execution from idle waiting while running, and shows clear labels', () => {
    expect(displayStateOf(session())).toBe('starting');
    expect(statePresentation(session()).label).toBe('启动中');

    const busy = session({ status: status('running', '', { activity: 'busy' }) });
    expect(displayStateOf(busy)).toBe('busy');
    expect(statePresentation(busy)).toMatchObject({ label: '执行中', tone: 'good', pulsing: true });

    const idle = session({ status: status('running', '', { activity: 'idle' }) });
    expect(displayStateOf(idle)).toBe('idle');
    expect(statePresentation(idle)).toMatchObject({ label: '待输入', tone: 'good', pulsing: false });

    expect(statePresentation(session({ status: status('switching') })).label).toBe('换号中');
    expect(statePresentation(session({ status: status('exhausted') })).label).toBe('额度耗尽');
    expect(statePresentation(session({ status: status('failed') })).label).toBe('已失败');
    expect(statePresentation(session({ status: status('running'), exitCode: 0 })).label).toBe('已停止');
  });
});

describe('sessionTitle', () => {
  it('uses the conversation title when known and falls back to the folder name', () => {
    expect(sessionTitle(session())).toBe('blog');
    expect(sessionTitle(session({ status: status('running', '', { title: '   ' }) }))).toBe('blog');
    expect(sessionTitle(session({ status: status('running', '', { title: '优化会话列表' }) }))).toBe(
      '优化会话列表',
    );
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

describe('detectConnectionProblem', () => {
  it('detects 401 auth errors and Eligibility Check network errors even with ANSI codes', () => {
    expect(detectConnectionProblem('\x1b[31mUNAUTHENTICATED (code 401)\x1b[0m: Request had invalid')).toBe('auth');
    expect(
      detectConnectionProblem('⚠ Eligibility Check\n  ⎿  Eligibility check failed: Post "https://...": EOF'),
    ).toBe('network');
    expect(detectConnectionProblem('Normal assistant output')).toBeNull();
  });
});
