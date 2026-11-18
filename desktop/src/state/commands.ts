// What the user can ask for, shared by menus, buttons and shortcuts.

import { getBridge } from '../bridge';
import type { MenuAction } from '../bridge';
import type { Session } from '../domain/types';
import { useAccounts } from './accounts';
import { saveLaunch } from './prefs';
import { isAlive, useSessions } from './sessions';
import type { StartOptions } from './sessions';
import { errorMessage, useUi } from './ui';
import type { SessionPreset } from './ui';

export function openNewSession(preset?: SessionPreset): void {
  useUi.getState().open({ kind: 'new-session', preset });
}

export function openAccounts(): void {
  useUi.getState().open({ kind: 'accounts' });
}

/** A running session asks first; an ended one just goes. */
export function requestCloseSession(id: string): void {
  const session = useSessions.getState().sessions.find((item) => item.id === id);
  if (!session) return;
  if (isAlive(session)) useUi.getState().open({ kind: 'close-session', id });
  else useSessions.getState().close(id);
}

export function requestQuit(): void {
  const ui = useUi.getState();
  if (ui.dialogs.some((dialog) => dialog.kind === 'quit')) return;
  if (useSessions.getState().sessions.some(isAlive)) ui.open({ kind: 'quit' });
  else void getBridge().quit();
}

/** Starts a session and remembers the choice for next time. */
export async function startSession(options: StartOptions): Promise<void> {
  try {
    await useSessions.getState().start(options);
    saveLaunch(options);
  } catch (error) {
    useUi.getState().notify(errorMessage(error), 'error');
    throw error;
  }
}

/** Reopens a session's conversation, optionally on another account, replacing the session. */
export async function resumeSession(session: Session, account: string): Promise<void> {
  const conversation = session.status?.conversation_id ?? '';
  await startSession({
    account,
    model: session.model,
    cwd: session.cwd,
    resume: conversation,
  });
  useSessions.getState().close(session.id);
}

export function handleMenu(action: MenuAction): void {
  const sessions = useSessions.getState();
  switch (action) {
    case 'new-session':
      openNewSession();
      break;
    case 'accounts':
      openAccounts();
      break;
    case 'close-session':
      if (sessions.activeId) requestCloseSession(sessions.activeId);
      break;
    case 'previous-session':
      sessions.cycle(-1);
      break;
    case 'next-session':
      sessions.cycle(1);
      break;
    case 'refresh-quota':
      void useAccounts.getState().refreshQuota(true);
      break;
    case 'quit':
      requestQuit();
      break;
  }
}
