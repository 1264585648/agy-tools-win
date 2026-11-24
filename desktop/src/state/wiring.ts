/**
 * Connecting the app to its backend: event subscriptions, start-up and the quota timer.
 *
 * [INPUT]
 * - bridge::Bridge, Unsubscribe (POS: 后端桥入口)
 * - domain/quota::AUTO_REFRESH_COOLDOWN_MS (POS: 额度读取与自动选号)
 * - domain/updateCheck::checkLatestRelease (POS: 更新检查)
 * - state/accounts::isWindowActive, useAccounts (POS: 账号状态)
 * - state/commands::handleMenu, requestQuit (POS: 用户命令)
 * - state/sessions::useSessions (POS: 会话状态)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - connect / boot / startQuotaTimer / repairHook: 订阅、启动、定时器、修复钩子
 * [POS] 后端接线。连接应用与后端：订阅事件、启动检查、额度定时刷新与钩子修复。
 */

import type { Bridge, Unsubscribe } from '../bridge';
import { AUTO_REFRESH_COOLDOWN_MS } from '../domain/quota';
import { checkLatestRelease } from '../domain/updateCheck';
import { isWindowActive, useAccounts } from './accounts';
import { handleMenu, requestQuit } from './commands';
import { useSessions } from './sessions';
import { errorMessage, useUi } from './ui';

export function connect(bridge: Bridge): Unsubscribe {
  const subscriptions = [
    bridge.onRefresh((event) => {
      useAccounts.getState().handleRefresh(event);
    }),
    bridge.onSessionStatus((id, status) => {
      useSessions.getState().applyStatus(id, status);
    }),
    bridge.onSessionExit((id, code) => {
      useSessions.getState().applyExit(id, code);
    }),
    bridge.onMenu(handleMenu),
    bridge.onCloseRequested(requestQuit),
  ];
  return () => {
    subscriptions.forEach((unsubscribe) => {
      unsubscribe();
    });
  };
}

export async function boot(bridge: Bridge): Promise<void> {
  const ui = useUi.getState();
  ui.setBoot({ phase: 'loading' });
  try {
    const health = await bridge.health();
    if (!health.agy_installed) {
      ui.setBoot({
        phase: 'blocked',
        title: '没有找到 Antigravity',
        detail: '请先安装 Antigravity 命令行工具（agy），再重新打开本应用。',
      });
      return;
    }
    ui.setHookProblem(health.hook_problem !== null);
    if (health.recovered_login) ui.notify('已恢复上次被中断的账号登录', 'info');
    ui.setHome(await bridge.defaultDirectory());
    await useAccounts.getState().load();
    useSessions.getState().restoreSaved();
    ui.setBoot({ phase: 'ready' });
    void useAccounts.getState().refreshQuota(false);
    if (!import.meta.env.VITEST) {
      void checkLatestRelease().then((update) => {
        if (!update) return;
        useUi.getState().setAvailableUpdate(update);
        useAccounts.getState().syncTray();
      });
    }
  } catch (error) {
    ui.setBoot({ phase: 'blocked', title: '无法启动', detail: errorMessage(error) });
  }
}

/** Keeps quota fresh while the app window is visible and focused. */
export function startQuotaTimer(): Unsubscribe {
  const refreshIfReady = () => {
    if (useUi.getState().boot.phase !== 'ready' || !isWindowActive()) return;
    void useAccounts.getState().refreshQuota(false);
  };
  const onVisibilityChange = () => {
    if (!document.hidden) refreshIfReady();
  };
  const timer = setInterval(refreshIfReady, AUTO_REFRESH_COOLDOWN_MS);
  window.addEventListener('focus', refreshIfReady);
  document.addEventListener('visibilitychange', onVisibilityChange);
  return () => {
    clearInterval(timer);
    window.removeEventListener('focus', refreshIfReady);
    document.removeEventListener('visibilitychange', onVisibilityChange);
  };
}

/** Repairs the hook that lets sessions report quota exhaustion. */
export async function repairHook(bridge: Bridge): Promise<void> {
  const ui = useUi.getState();
  try {
    await bridge.installHook();
    ui.setHookProblem(false);
    ui.notify('已启用额度用尽提醒', 'success');
  } catch (error) {
    ui.notify(errorMessage(error), 'error');
  }
}
