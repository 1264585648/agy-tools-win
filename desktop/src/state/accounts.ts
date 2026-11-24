/**
 * [INPUT]
 * - bridge::getBridge, RefreshEvent (POS: 后端桥入口)
 * - domain/palette::assignColors, ColorAssignments (POS: 账号配色)
 * - domain/region::countryPageUrl (POS: 账号地区)
 * - domain/types::Account, AccountsSnapshot (POS: 领域类型)
 * - state/prefs::loadColors, saveColors (POS: 本地偏好)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - useAccounts: 账号状态仓库
 * - accountOf: 按邮箱取账号
 * [POS] 账号状态。账号快照、账号颜色与额度刷新进度；刷新、轮换开关、移除账号都经桥完成。
 */

import { create } from 'zustand';
import { getBridge } from '../bridge';
import type { RefreshEvent } from '../bridge';
import { assignColors } from '../domain/palette';
import type { ColorAssignments } from '../domain/palette';
import { countryPageUrl } from '../domain/region';
import { traySummary } from '../domain/tray';
import type { Account, AccountsSnapshot } from '../domain/types';
import { loadColors, saveColors } from './prefs';
import { errorMessage, useUi } from './ui';

/** A refresh that gave way to a session starting is tried again after this long. */
const RETRY_AFTER_YIELD_MS = 20_000;

interface RefreshProgress {
  position: number;
  total: number;
}

interface AccountsState {
  snapshot: AccountsSnapshot | null;
  colors: ColorAssignments;
  refresh: RefreshProgress | null;
  /** Epoch milliseconds of the last finished refresh. */
  refreshedAt: number;
  load: () => Promise<void>;
  reload: () => Promise<void>;
  refreshQuota: (force?: boolean) => Promise<void>;
  handleRefresh: (event: RefreshEvent) => void;
  setRotation: (email: string, enabled: boolean) => Promise<void>;
  remove: (email: string) => Promise<void>;
  /** Opens Google's page naming the country the account is associated with. */
  openCountryPage: (email: string) => Promise<void>;
  syncTray: () => void;
}

export function accountOf(snapshot: AccountsSnapshot | null, email: string): Account | undefined {
  return snapshot?.accounts.find((account) => account.email === email);
}

export const useAccounts = create<AccountsState>()((set, get) => {
  const syncTrayWith = (snapshot: AccountsSnapshot | null) => {
    if (!snapshot) return;
    const updateVersion = useUi.getState().availableUpdate?.version;
    void getBridge()
      .updateTray(traySummary(snapshot, Date.now(), updateVersion))
      .catch(() => undefined);
  };

  const apply = (snapshot: AccountsSnapshot) => {
    const previous = get().colors;
    const colors = assignColors(
      previous,
      snapshot.accounts.map((account) => account.email),
    );
    if (JSON.stringify(colors) !== JSON.stringify(previous)) saveColors(colors);
    set({ snapshot, colors });
    syncTrayWith(snapshot);
  };

  return {
    snapshot: null,
    colors: loadColors(),
    refresh: null,
    refreshedAt: 0,

    load: async () => {
      apply(await getBridge().accounts());
    },

    reload: async () => {
      try {
        apply(await getBridge().accounts());
      } catch (error) {
        useUi.getState().notify(errorMessage(error), 'error');
      }
    },

    refreshQuota: async (force = false) => {
      if (get().refresh) return;
      set({ refresh: { position: 0, total: 0 } });
      try {
        await getBridge().startRefresh(force);
      } catch (error) {
        set({ refresh: null });
        useUi.getState().notify(errorMessage(error), 'error');
      }
    },

    handleRefresh: (event) => {
      switch (event.event) {
        case 'progress':
          set({ refresh: { position: event.position, total: event.total } });
          void get().reload();
          break;
        case 'yielded':
          setTimeout(() => void get().refreshQuota(false), RETRY_AFTER_YIELD_MS);
          break;
        case 'exit':
          set({ refresh: null, refreshedAt: Date.now() });
          void get().reload();
          break;
        case 'done':
          break;
      }
    },

    setRotation: async (email, enabled) => {
      const { snapshot } = get();
      if (!snapshot) return;
      apply({
        ...snapshot,
        accounts: snapshot.accounts.map((account) =>
          account.email === email ? { ...account, in_rotation: enabled } : account,
        ),
      });
      try {
        await getBridge().setRotation(email, enabled);
      } catch (error) {
        useUi.getState().notify(errorMessage(error), 'error');
        await get().reload();
      }
    },

    remove: async (email) => {
      try {
        await getBridge().removeAccount(email);
        await get().reload();
      } catch (error) {
        useUi.getState().notify(errorMessage(error), 'error');
      }
    },

    openCountryPage: async (email) => {
      try {
        await getBridge().openUrl(countryPageUrl(email));
      } catch {
        useUi.getState().notify('没能打开链接', 'error');
      }
    },

    syncTray: () => {
      syncTrayWith(get().snapshot);
    },
  };
});
