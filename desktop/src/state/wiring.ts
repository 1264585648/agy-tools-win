/**
 * Connecting the app to its backend: event subscriptions, start-up and the quota timer.
 *
 * [INPUT]
 * - bridge::Bridge, Unsubscribe (POS: 后端桥入口)
 * - domain/quota::familyOf (POS: 额度读取与自动选号)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/commands::handleMenu, requestQuit (POS: 用户命令)
 * - state/sessions::useSessions (POS: 会话状态)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - connect / boot / startQuotaTimer / repairHook: 订阅、启动、定时器、修复钩子
 * [POS] 后端接线。连接应用与后端：订阅事件、启动检查、额度定时刷新与钩子修复。
 */

import type { Bridge, Unsubscribe } from '../bridge';
import { familyOf } from '../domain/quota';
import { useAccounts } from './accounts';
import { handleMenu, requestQuit } from './commands';
import { useSessions } from './sessions';
import { errorMessage, useUi } from './ui';

const QUOTA_CHECK_MS = 5 * 60_000;
/** Coming back to the window refreshes the quota when the numbers are older than this. */
const STALE_ON_FOCUS_MS = 3 * 60_000;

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
    // The quota list shows the family of the model the visible session runs on.
    useSessions.subscribe((state, previous) => {
      if (state.activeId === previous.activeId) return;
      const model = state.sessions.find((session) => session.id === state.activeId)?.model ?? '';
      const family = familyOf(model);
      if (family) useUi.getState().setFamily(family);
    }),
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
    ui.setBoot({ phase: 'ready' });
    void useAccounts.getState().refreshQuota(false);
  } catch (error) {
    ui.setBoot({ phase: 'blocked', title: '无法启动', detail: errorMessage(error) });
  }
}

/** Keeps quota fresh while the app is open. */
export function startQuotaTimer(): Unsubscribe {
  const refreshIfReady = () => {
    if (useUi.getState().boot.phase === 'ready') void useAccounts.getState().refreshQuota(false);
  };
  const timer = setInterval(refreshIfReady, QUOTA_CHECK_MS);
  const onFocus = () => {
    if (Date.now() - useAccounts.getState().refreshedAt > STALE_ON_FOCUS_MS) refreshIfReady();
  };
  window.addEventListener('focus', onFocus);
  return () => {
    clearInterval(timer);
    window.removeEventListener('focus', onFocus);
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
