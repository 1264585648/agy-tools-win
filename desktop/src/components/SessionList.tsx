import type { CSSProperties } from 'react';
import { currentAccount, isRotating, modeLabel, phaseOf } from '../domain/session';
import type { Phase } from '../domain/session';
import { localPart } from '../domain/format';
import type { Session } from '../domain/types';
import { requestCloseSession } from '../state/commands';
import { useSessions } from '../state/sessions';
import { Avatar } from './ui/Avatar';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';
import { Spinner } from './ui/Spinner';

const PHASE_DOT: Record<Exclude<Phase, 'starting' | 'switching'>, string> = {
  running: 'var(--good)',
  exhausted: 'var(--warn)',
  failed: 'var(--low)',
  ended: 'var(--text-3)',
};

function PhaseMark({ phase }: { phase: Phase }) {
  if (phase === 'starting' || phase === 'switching') return <Spinner />;
  return <span className="dot" style={{ '--dot': PHASE_DOT[phase] } as CSSProperties} />;
}

function accountLine(session: Session): string {
  const account = currentAccount(session);
  const mode = modeLabel(session);
  return account === '' ? mode : `${localPart(account)} · ${isRotating(session) ? mode : '固定'}`;
}

function SessionItem({ session, active }: { session: Session; active: boolean }) {
  const activate = useSessions((state) => state.activate);
  const phase = phaseOf(session);
  const account = currentAccount(session);
  return (
    <li className={`session-item${active ? ' is-active' : ''}`}>
      <button
        className="session-item__main"
        aria-current={active}
        onClick={() => {
          activate(session.id);
        }}
      >
        {account === '' ? (
          <span className="session-item__rotate">
            <Icon name="rotate" size={14} />
          </span>
        ) : (
          <Avatar email={account} size={22} />
        )}
        <span className="session-item__text">
          <span className="session-item__title">{session.title}</span>
          <span className="session-item__sub">{accountLine(session)}</span>
        </span>
        <PhaseMark phase={phase} />
      </button>
      <Button
        className="session-item__close"
        variant="ghost"
        small
        aria-label={`关闭会话 ${session.title}`}
        icon={<Icon name="x" size={12} />}
        onClick={() => {
          requestCloseSession(session.id);
        }}
      />
    </li>
  );
}

export function SessionList() {
  const sessions = useSessions((state) => state.sessions);
  const activeId = useSessions((state) => state.activeId);
  return (
    <section className="panel panel--sessions" aria-label="会话">
      <h3 className="panel__title">会话</h3>
      {sessions.length === 0 ? (
        <p className="panel__empty">还没有会话</p>
      ) : (
        <ul className="session-list">
          {sessions.map((session) => (
            <SessionItem key={session.id} session={session} active={session.id === activeId} />
          ))}
        </ul>
      )}
    </section>
  );
}
