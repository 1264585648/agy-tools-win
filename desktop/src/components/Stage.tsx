import { useEffect, useRef } from 'react';
import { useSessions } from '../state/sessions';
import { useUi } from '../state/ui';
import { EmptyStage } from './EmptyStage';
import { HookBanner } from './HookBanner';
import { SessionBanner } from './SessionBanner';
import { SessionHeader } from './SessionHeader';
import { TerminalHost } from './TerminalHost';

export function Stage() {
  const sessions = useSessions((state) => state.sessions);
  const activeId = useSessions((state) => state.activeId);
  const setStage = useUi((state) => state.setStage);
  const stage = useRef<HTMLElement>(null);
  const active = sessions.find((session) => session.id === activeId);

  useEffect(() => {
    const element = stage.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setStage({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, [setStage]);

  return (
    <main className="stage" ref={stage}>
      <HookBanner />
      {active ? (
        <>
          <SessionHeader session={active} />
          <SessionBanner session={active} />
        </>
      ) : (
        <div className="stage__titlebar" data-tauri-drag-region />
      )}
      <div className="stage__body">
        {sessions.length === 0 && <EmptyStage />}
        {sessions.map((session) => (
          <TerminalHost key={session.id} session={session} active={session.id === activeId} />
        ))}
      </div>
    </main>
  );
}
