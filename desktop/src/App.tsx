import { useEffect } from 'react';
import { loadBridge } from './bridge';
import { BootScreen } from './components/BootScreen';
import { DialogHost } from './components/DialogHost';
import { Sidebar } from './components/Sidebar';
import { Stage } from './components/Stage';
import { Toasts } from './components/ui/Toasts';
import { repairSwappedClicks } from './platform/swappedClicks';
import { useSessions } from './state/sessions';
import { useUi } from './state/ui';
import { boot, connect, startQuotaTimer } from './state/wiring';

/** ⌘1 … ⌘9 jump to the n-th session. */
function useSessionShortcuts(): void {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!event.metaKey || event.altKey || event.shiftKey || !/^[1-9]$/.test(event.key)) return;
      const { sessions, activate } = useSessions.getState();
      const target = sessions[Number(event.key) - 1];
      if (target) {
        event.preventDefault();
        activate(target.id);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
    };
  }, []);
}

function useSwappedClickRepair(): void {
  useEffect(() => repairSwappedClicks(document), []);
}

function useBackend(): void {
  useEffect(() => {
    let stopped = false;
    const cleanups: (() => void)[] = [];
    void loadBridge().then(async (bridge) => {
      if (stopped) return;
      cleanups.push(connect(bridge), startQuotaTimer());
      await boot(bridge);
    });
    return () => {
      stopped = true;
      cleanups.forEach((cleanup) => {
        cleanup();
      });
    };
  }, []);
}

export function App() {
  const state = useUi((ui) => ui.boot);
  useBackend();
  useSessionShortcuts();
  useSwappedClickRepair();

  if (state.phase !== 'ready') return <BootScreen state={state} />;
  return (
    <>
      <div className="app">
        <Sidebar />
        <Stage />
      </div>
      <DialogHost />
      <Toasts />
    </>
  );
}
