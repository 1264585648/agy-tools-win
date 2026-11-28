/**
 * [INPUT]
 * - bridge::loadBridge (POS: 后端桥入口)
 * - components/BootScreen::BootScreen (POS: 启动画面)
 * - components/DialogHost::DialogHost (POS: 对话框宿主)
 * - components/NavRail::NavRail (POS: 主导航)
 * - components/UpdateBanner::UpdateBanner (POS: 版本更新横幅)
 * - components/pages/AccountsPage::AccountsPage (POS: 账号页)
 * - components/pages/DashboardPage::DashboardPage (POS: 仪表盘)
 * - components/pages/SettingsPage::SettingsPage (POS: 设置页)
 * - components/ui/Toasts::Toasts (POS: 轻提示列表)
 * - platform/swappedClicks::repairSwappedClicks (POS: 触控板点击修复)
 * - state/ui::useUi (POS: 界面状态)
 * - state/wiring::boot, connect, startQuotaTimer, startUpdateTimer (POS: 后端接线)
 * - state/watcher::startLowQuotaWatcher (POS: 低额度看护)
 * [OUTPUT]
 * - App: 应用根组件
 * [POS] 应用根组件。按启动状态显示启动画面或主界面（主导航 + 仪表盘 / 账号 / 设置、对话框、提示条），
 *       并接上后端事件、额度定时器、低额度看护与更新检查。
 */

import { useEffect } from 'react';
import { loadBridge } from './bridge';
import { BootScreen } from './components/BootScreen';
import { DialogHost } from './components/DialogHost';
import { NavRail } from './components/NavRail';
import { UpdateBanner } from './components/UpdateBanner';
import { AccountsPage } from './components/pages/AccountsPage';
import { DashboardPage } from './components/pages/DashboardPage';
import { SettingsPage } from './components/pages/SettingsPage';
import { Toasts } from './components/ui/Toasts';
import { repairSwappedClicks } from './platform/swappedClicks';
import { useUi } from './state/ui';
import { startLowQuotaWatcher } from './state/watcher';
import { boot, connect, startQuotaTimer, startUpdateTimer } from './state/wiring';

function useSwappedClickRepair(): void {
  useEffect(() => repairSwappedClicks(document), []);
}

function useBackend(): void {
  useEffect(() => {
    let stopped = false;
    const cleanups: (() => void)[] = [];
    void loadBridge().then(async (bridge) => {
      if (stopped) return;
      cleanups.push(connect(bridge), startQuotaTimer(), startUpdateTimer(bridge), startLowQuotaWatcher());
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
  const page = useUi((ui) => ui.page);

  useBackend();
  useSwappedClickRepair();

  if (state.phase !== 'ready') return <BootScreen state={state} />;
  return (
    <>
      <div className="shell">
        <NavRail />
        <div className="shell__main">
          <UpdateBanner />
          <div className="shell__page">
            {page === 'dashboard' && <DashboardPage />}
            {page === 'accounts' && <AccountsPage />}
            {page === 'settings' && <SettingsPage />}
          </div>
        </div>
      </div>
      <DialogHost />
      <Toasts />
    </>
  );
}
