/**
 * [INPUT]
 * - bridge::loadBridge (POS: 后端桥入口)
 * - components/BootScreen::BootScreen (POS: 启动画面)
 * - components/DialogHost::DialogHost (POS: 对话框宿主)
 * - components/Sidebar::Sidebar (POS: 侧栏)
 * - components/Stage::Stage (POS: 舞台)
 * - components/ui/Toasts::Toasts (POS: 轻提示列表)
 * - platform/swappedClicks::repairSwappedClicks (POS: 触控板点击修复)
 * - state/sessions::useSessions (POS: 会话状态)
 * - state/ui::useUi (POS: 界面状态)
 * - state/wiring::boot, connect, startQuotaTimer (POS: 后端接线)
 * [OUTPUT]
 * - App: 应用根组件
 * [POS] 应用根组件。按启动状态显示启动画面或主界面（侧栏、舞台、对话框、提示条），并接上后端事件、
 *       额度定时器、⌘1…⌘9 会话快捷键与触控板点击修复。
 */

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
