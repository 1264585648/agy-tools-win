/**
 * What the user can ask for, shared by menus and buttons.
 *
 * [INPUT]
 * - bridge::getBridge, MenuAction (POS: 后端桥入口)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - openAccounts / openAbout / requestQuit: 切换到账号页、关于、退出
 * - downloadUpdate / requestApplyUpdate / applyUpdateNow: 应用内下载并重启更新
 * - handleMenu: 响应菜单
 * [POS] 用户命令。菜单与界面按钮触发的动作：切换页面、打开对话框、退出与版本更新。
 */

import { getBridge } from '../bridge';
import type { MenuAction } from '../bridge';
import { useAccounts } from './accounts';
import { errorMessage, useUi } from './ui';

export function openAccounts(): void {
  useUi.getState().setPage('accounts');
}

export function openAbout(): void {
  useUi.getState().open({ kind: 'about' });
}

export function requestQuit(): void {
  void getBridge().quit();
}

export async function downloadUpdate(): Promise<void> {
  const ui = useUi.getState();
  const current = ui.updateState;
  if (!current || (current.kind !== 'available' && current.kind !== 'error')) return;
  const { update } = current;
  if (!update.download_url) {
    await getBridge().openUrl(update.url);
    return;
  }
  ui.setUpdateState({ kind: 'downloading', update });
  try {
    await getBridge().prepareUpdate(update);
    useUi.getState().setUpdateState({ kind: 'ready', update });
  } catch (error) {
    useUi.getState().setUpdateState({ kind: 'error', update, message: errorMessage(error) });
  }
}

export async function applyUpdateNow(): Promise<void> {
  const ui = useUi.getState();
  const current = ui.updateState;
  if (!current || current.kind !== 'ready') return;
  const { update } = current;
  ui.setUpdateState({ kind: 'restarting', update });
  try {
    await getBridge().applyUpdate();
  } catch (error) {
    useUi.getState().setUpdateState({ kind: 'error', update, message: errorMessage(error) });
  }
}

/** Nothing runs inside the app any more, so an update can always restart it right away. */
export function requestApplyUpdate(): void {
  if (useUi.getState().updateState?.kind !== 'ready') return;
  void applyUpdateNow();
}

export function handleMenu(action: MenuAction): void {
  switch (action) {
    case 'accounts':
      openAccounts();
      break;
    case 'refresh-quota':
      void useAccounts.getState().refreshQuota(true);
      break;
    case 'open-update': {
      const update = useUi.getState().updateState?.update;
      if (update) void getBridge().openUrl(update.url);
      break;
    }
    case 'quit':
      requestQuit();
      break;
  }
}
