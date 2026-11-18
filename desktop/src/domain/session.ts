// What a session looks like to the user: where it is in its life and which account it is on.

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
