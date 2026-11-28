/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/types::ClientStatus, ClientsStatus, ClientTarget (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - CLIENT_LABELS / CLIENT_SHORT_LABELS: 各客户端的展示名称
 * - installedTargets / launchableTargets: 已安装或可切换的客户端清单
 * - useIde: 桌面客户端 / IDE / ACP 启动与切号状态仓库
 * [POS] 客户端与 IDE 状态。从账号快照读取各端状态，负责无感热切号与拉起客户端 / IDE。
 */

import { create } from 'zustand';
import { getBridge } from '../bridge';
import { localPart } from '../domain/format';
import type { ClientStatus, ClientsStatus, ClientTarget } from '../domain/types';
import { useAccounts } from './accounts';
import { errorMessage, useUi } from './ui';

export const CLIENT_LABELS: Record<ClientTarget, string> = {
  classic: 'Antigravity 客户端',
  ide: 'Antigravity IDE',
  acp: 'IDE 插件 (ACP)',
};

export const CLIENT_SHORT_LABELS: Record<ClientTarget, string> = {
  classic: '客户端',
  ide: 'IDE',
  acp: 'IDE 插件',
};

const TARGET_ORDER: readonly ClientTarget[] = ['classic', 'ide', 'acp'];
const LAUNCHABLE_ORDER: readonly ClientTarget[] = ['classic', 'ide'];

export interface InstalledTarget {
  target: ClientTarget;
  status: ClientStatus;
}

export function installedTargets(clients: ClientsStatus | undefined): InstalledTarget[] {
  if (!clients) return [];
  return TARGET_ORDER.filter((target) => clients[target].installed).map((target) => ({
    target,
    status: clients[target],
  }));
}

export function launchableTargets(clients: ClientsStatus | undefined): InstalledTarget[] {
  if (!clients) return [];
  return LAUNCHABLE_ORDER.filter((target) => clients[target].installed).map((target) => ({
    target,
    status: clients[target],
  }));
}

interface OpeningTask {
  target: ClientTarget;
  email: string;
}

interface IdeState {
  /** Which client target & account is currently opening/switching; null when idle. */
  opening: OpeningTask | null;
  /** Opens or switches `target`, signed in as `email` first when one is given. */
  open: (target: ClientTarget, email?: string) => Promise<void>;
}

export const useIde = create<IdeState>()((set, get) => ({
  opening: null,

  open: async (target, email) => {
    if (get().opening !== null) return;
    set({ opening: { target, email: email ?? '' } });
    const ui = useUi.getState();
    const label = CLIENT_LABELS[target];
    try {
      const result = await getBridge().openClient(target, email);
      const who = email ? `（${localPart(email)}）` : '';
      if (target === 'acp') {
        ui.notify(`已切换 ${label} 账号${who}`, 'success');
      } else if (result.switched && result.hot_switched) {
        ui.notify(`已无感切换 ${label} 账号${who}，窗口无需重启`, 'success');
      } else if (result.switched) {
        ui.notify(`已切换账号并打开 ${label}${who}`, 'success');
      } else if (!result.started) {
        ui.notify(`${label} 已经在运行${who}`, 'info');
      } else {
        ui.notify(`已打开 ${label}${who}`, 'success');
      }
    } catch (error) {
      ui.notify(errorMessage(error), 'error');
    } finally {
      set({ opening: null });
      void useAccounts.getState().reload();
    }
  },
}));
