/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/types::ClientStatus, ClientsStatus, ClientTarget (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/settings::SwitchTarget, useSettings (POS: 用户设置)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - CLIENT_LABELS / CLIENT_SHORT_LABELS: 各客户端的展示名称
 * - installedTargets / launchableTargets: 已安装或可切换的客户端清单
 * - switchTargetOf / currentEmailOf: 「切换」作用的客户端与它当前登录的账号
 * - useIde: 桌面客户端 / IDE / ACP 启动与切号状态仓库（open / switchTo）
 * [POS] 客户端与 IDE 状态。从账号快照读取各端状态，负责一键切换账号（运行中无感热切）与拉起客户端。
 */

import { create } from 'zustand';
import { getBridge } from '../bridge';
import { localPart } from '../domain/format';
import type { ClientStatus, ClientsStatus, ClientTarget } from '../domain/types';
import { useAccounts } from './accounts';
import { useSettings } from './settings';
import type { SwitchTarget } from './settings';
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

/** The client 「切换」 acts on: the chosen one if installed, else the first installed. */
export function switchTargetOf(
  clients: ClientsStatus | undefined,
  preferred: SwitchTarget,
): ClientTarget | null {
  const launchable = launchableTargets(clients).map(({ target }) => target);
  if (preferred !== 'auto' && launchable.includes(preferred)) return preferred;
  return launchable[0] ?? null;
}

/** The account that client is signed in as; "" when unknown or nothing is installed. */
export function currentEmailOf(clients: ClientsStatus | undefined, preferred: SwitchTarget): string {
  const target = switchTargetOf(clients, preferred);
  return target && clients ? clients[target].email : '';
}

interface OpeningTask {
  target: ClientTarget;
  email: string;
}

interface OpenOptions {
  /** Start the client when it is not running; defaults to true. */
  launch?: boolean;
  /** Say nothing on success (an automatic switch reports itself). */
  quiet?: boolean;
}

interface IdeState {
  /** Which client target & account is currently opening/switching; null when idle. */
  opening: OpeningTask | null;
  /** Opens or switches `target`, signed in as `email` first when one is given. */
  open: (target: ClientTarget, email?: string, options?: OpenOptions) => Promise<boolean>;
  /** 「切换」: moves the client chosen in settings to `email`, launching it if set to. */
  switchTo: (email: string, options?: OpenOptions) => Promise<boolean>;
}

function report(target: ClientTarget, email: string | undefined, launched: boolean, result: {
  started: boolean;
  switched: boolean;
  hot_switched?: boolean;
}): void {
  const ui = useUi.getState();
  const label = CLIENT_LABELS[target];
  const who = email ? `（${localPart(email)}）` : '';
  if (target === 'acp') ui.notify(`已切换 ${label} 账号${who}`, 'success');
  else if (result.switched && result.hot_switched) ui.notify(`已切换 ${label} 账号${who}，窗口无需重启`, 'success');
  else if (result.switched && !result.started && !launched) ui.notify(`已切换 ${label} 账号${who}，下次打开生效`, 'success');
  else if (result.switched) ui.notify(`已切换账号并打开 ${label}${who}`, 'success');
  else if (!result.started) ui.notify(`${label} 已经在使用这个账号${who}`, 'info');
  else ui.notify(`已打开 ${label}${who}`, 'success');
}

export const useIde = create<IdeState>()((set, get) => ({
  opening: null,

  open: async (target, email, options = {}) => {
    if (get().opening !== null) return false;
    set({ opening: { target, email: email ?? '' } });
    const launch = options.launch ?? true;
    try {
      const result = await getBridge().openClient(target, email, launch);
      if (!options.quiet) report(target, email, launch, result);
      return true;
    } catch (error) {
      useUi.getState().notify(errorMessage(error), 'error');
      return false;
    } finally {
      set({ opening: null });
      void useAccounts.getState().reload();
    }
  },

  switchTo: async (email, options = {}) => {
    const settings = useSettings.getState();
    const target = switchTargetOf(useAccounts.getState().snapshot?.clients, settings.switchTarget);
    if (target === null) {
      useUi.getState().notify('本机没有找到 Antigravity 客户端或 IDE，无法切换', 'error');
      return false;
    }
    return get().open(target, email, { launch: settings.launchAfterSwitch, ...options });
  },
}));
