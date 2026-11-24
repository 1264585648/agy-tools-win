/**
 * What a session looks like to the user: where it is in its life and which account it is on.
 *
 * [INPUT]
 * - domain/format::folderName (POS: 文案格式化)
 * - domain/types::AUTO, Session, SessionState (POS: 领域类型)
 * [OUTPUT]
 * - phaseOf / displayStateOf / statePresentation / sessionTitle / currentAccount / isRotating / modeLabel /
 *   detectConnectionProblem
 * [POS] 会话状态语义。会话对用户呈现的状态：处于生命周期的哪一段、当前用的是哪个账号。
 */

import { folderName } from './format';
import { AUTO } from './types';
import type { Session, SessionState } from './types';

export type Phase = SessionState | 'ended';
export type DisplayState = Exclude<Phase, 'running'> | 'busy' | 'idle';
export type StateTone = 'accent' | 'good' | 'warn' | 'low' | 'muted';

export interface StatePresentation {
  state: DisplayState;
  label: string;
  tone: StateTone;
  spinning: boolean;
  pulsing: boolean;
}

const PRESENTATION: Record<DisplayState, StatePresentation> = {
  starting: { state: 'starting', label: '启动中', tone: 'accent', spinning: true, pulsing: false },
  busy: { state: 'busy', label: '执行中', tone: 'good', spinning: false, pulsing: true },
  idle: { state: 'idle', label: '待输入', tone: 'good', spinning: false, pulsing: false },
  switching: { state: 'switching', label: '换号中', tone: 'accent', spinning: true, pulsing: false },
  exhausted: { state: 'exhausted', label: '额度耗尽', tone: 'warn', spinning: false, pulsing: false },
  failed: { state: 'failed', label: '已失败', tone: 'low', spinning: false, pulsing: false },
  ended: { state: 'ended', label: '已停止', tone: 'muted', spinning: false, pulsing: false },
};

export function phaseOf(session: Session): Phase {
  if (session.status?.state === 'failed') return 'failed';
  if (session.exitCode !== undefined) return 'ended';
  return session.status?.state ?? 'starting';
}

export function displayStateOf(session: Session): DisplayState {
  const phase = phaseOf(session);
  if (phase !== 'running') return phase;
  return session.status?.activity === 'busy' ? 'busy' : 'idle';
}

export function statePresentation(session: Session): StatePresentation {
  return PRESENTATION[displayStateOf(session)];
}

export function sessionTitle(session: Session): string {
  const reported = session.status?.title?.trim() ?? '';
  return reported !== '' ? reported : folderName(session.cwd);
}

/** The account the session is on right now; empty while auto rotation has not chosen one. */
export function currentAccount(session: Session): string {
  return session.status?.account || (session.account === AUTO ? '' : session.account);
}

export function isRotating(session: Session): boolean {
  return session.account === AUTO;
}

export function modeLabel(session: Session): string {
  return isRotating(session) ? '自动轮换' : '固定账号';
}

// eslint-disable-next-line no-control-regex
const ANSI_ESCAPE_RE = /\x1b\[[0-9;?]*[ -/]*[@-~]/g;

/** Detect terminal-level auth or network failures where the process stays alive without a Stop hook. */
export function detectConnectionProblem(text: string): 'auth' | 'network' | null {
  const clean = text.replace(ANSI_ESCAPE_RE, '');
  if (/UNAUTHENTICATED\s*\(code\s*401\)/i.test(clean)) return 'auth';
  if (/Eligibility check failed:/i.test(clean)) return 'network';
  return null;
}
