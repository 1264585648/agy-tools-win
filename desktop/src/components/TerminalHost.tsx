/**
 * [INPUT]
 * - components/ui/Spinner::Spinner (POS: 加载指示)
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/session::isRotating, phaseOf (POS: 会话状态语义)
 * - domain/types::Session (POS: 领域类型)
 * - terminal/managed::terminalOf (POS: 托管终端)
 * [OUTPUT]
 * - TerminalHost: 一个会话的终端视图
 * [POS] 终端视图。显示一个会话的终端；隐藏的会话保持尺寸，因此保持正确的行列。
 */

import { useEffect, useRef } from 'react';
import { localPart } from '../domain/format';
import { isRotating, phaseOf } from '../domain/session';
import type { Session } from '../domain/types';
import { terminalOf } from '../terminal/managed';
import { Spinner } from './ui/Spinner';

function progressText(session: Session): string {
  const phase = phaseOf(session);
  if (phase === 'switching') return session.status?.message || '正在切换账号…';
  return isRotating(session)
    ? '正在选择额度最充足的账号…'
    : `正在使用 ${localPart(session.account)} 启动…`;
}

/** One session's terminal. Hidden ones keep their size, so they stay correctly fitted. */
export function TerminalHost({ session, active }: { session: Session; active: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const phase = phaseOf(session);

  useEffect(() => {
    const element = host.current;
    const terminal = terminalOf(session.id);
    if (!element || !terminal) return;
    terminal.attach(element);
    const observer = new ResizeObserver(() => {
      terminal.fit();
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, [session.id]);

  useEffect(() => {
    if (!active) return;
    const terminal = terminalOf(session.id);
    terminal?.fit();
    terminal?.focus();
  }, [active, session.id]);

  return (
    <div className={`terminal-host${active ? ' is-active' : ''}`} aria-hidden={!active}>
      <div ref={host} className="terminal-host__screen" />
      {active && (phase === 'starting' || phase === 'switching') && (
        <div className="terminal-host__overlay" role="status">
          <Spinner />
          <span>{progressText(session)}</span>
        </div>
      )}
    </div>
  );
}
