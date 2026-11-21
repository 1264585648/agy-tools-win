/**
 * What a session looks like to the user: where it is in its life and which account it is on.
 *
 * [INPUT]
 * - domain/types::AUTO, Session, SessionState (POS: 领域类型)
 * [OUTPUT]
 * - phaseOf / currentAccount / isRotating / modeLabel: 会话的阶段、当前账号、是否自动轮换与模式文案
 * [POS] 会话状态语义。会话对用户呈现的状态：处于生命周期的哪一段、当前用的是哪个账号。
 */

import { AUTO } from './types';
import type { Session, SessionState } from './types';

export type Phase = SessionState | 'ended';

export function phaseOf(session: Session): Phase {
  if (session.status?.state === 'failed') return 'failed';
  if (session.exitCode !== undefined) return 'ended';
  return session.status?.state ?? 'starting';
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
