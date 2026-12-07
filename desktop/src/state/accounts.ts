/**
 * [INPUT]
 * - bridge::getBridge, RefreshEvent (POS: 后端桥入口)
 * - domain/palette::assignColors, ColorAssignments (POS: 账号配色)
 * - domain/quota::hasDueAccount, healthOf, needsAutoRefresh, staleReason (POS: 额度读取)
 * - domain/region::countryPageUrl (POS: 账号地区)
 * - domain/types::Account, AccountsSnapshot, DiscoveredAccount (POS: 领域类型)
 * - state/prefs::loadColors, saveColors (POS: 本地偏好)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - useAccounts: 账号状态仓库
 * - accountOf: 按邮箱取账号
 * - isWindowActive: 当前窗口是否处于前台可见且聚焦状态
 * [POS] 账号状态。账号快照、账号颜色与额度刷新进度；刷新、移除账号、标签备注都经桥完成。
 *       另外记着本机发现的可导入账号，并负责导入。
 */

import { create } from 'zustand';
import { getBridge } from '../bridge';
import type { RefreshEvent } from '../bridge';
import { localPart } from '../domain/format';
import { assignColors } from '../domain/palette';
import type { ColorAssignments } from '../domain/palette';
import { hasDueAccount, healthOf, needsAutoRefresh, staleReason } from '../domain/quota';
import { countryPageUrl, regionLabel } from '../domain/region';
import { traySummary } from '../domain/tray';
import type { Account, AccountsSnapshot, DiscoveredAccount } from '../domain/types';
import { loadColors, saveColors } from './prefs';
import { errorMessage, useUi } from './ui';

/** A refresh that gave way to a session starting is tried again after this long. */
const RETRY_AFTER_YIELD_MS = 20_000;

interface RefreshProgress {
  position: number;
  total: number;
  targetEmail?: string;
}

interface AccountsState {
  snapshot: AccountsSnapshot | null;
  colors: ColorAssignments;
  refresh: RefreshProgress | null;
  /** Epoch milliseconds of the last finished refresh. */
  refreshedAt: number;
  load: () => Promise<void>;
  reload: () => Promise<void>;
  /** `quiet`: a scheduled check of one account; its outcome is not announced. */
  refreshQuota: (force?: boolean, email?: string, quiet?: boolean) => Promise<void>;
  handleRefresh: (event: RefreshEvent) => void;
  remove: (email: string) => Promise<void>;
  /** Removes several accounts at once; true when it went through. */
  removeMany: (emails: readonly string[]) => Promise<boolean>;
  /** Saves an account's tags, note, and optional Policy country; true when it went through. */
  setMeta: (email: string, tags: string[], note: string, country?: string) => Promise<boolean>;
  /** Opens Google's page naming the country the account is associated with. */
  openCountryPage: (email: string) => Promise<void>;
  /** Manual-trigger in-app WebView2 Policy country check (falls back to external browser). */
  checkCountry: (email: string) => Promise<void>;
  /** Persists a Policy country detected by the in-app WebView2 checker. */
  applyDetectedCountry: (email: string, country: string) => Promise<void>;
  /** Logins found elsewhere on this machine, as of the last look. */
  discovered: DiscoveredAccount[];
  importing: boolean;
  /** Looks again; quiet on failure, since nothing depends on it. */
  discover: () => Promise<void>;
  /** Imports the given new candidates, or all of them for `null`. */
  importDiscovered: (emails: string[] | null) => Promise<void>;
  syncTray: () => void;
}

export function accountOf(snapshot: AccountsSnapshot | null, email: string): Account | undefined {
  return snapshot?.accounts.find((account) => account.email === email);
}

/** Auto refreshes run only while the current window is visible and focused. */
export function isWindowActive(): boolean {
  if (typeof document === 'undefined') return true;
  if (document.hidden) return false;
  return typeof document.hasFocus !== 'function' || document.hasFocus();
}

function reportRefreshOutcome(accounts: readonly Account[], exitCode: number | null): void {
  const ui = useUi.getState();
  const relogin = accounts.filter(
    (account) => healthOf(account) === 'login' || staleReason(account.quota)?.suggestRelogin === true,
  );
  if (relogin.length > 0) {
    const names = relogin.map((account) => localPart(account.email)).join('、');
    ui.notify(`账号登录已失效（${names}），请到账号管理重新登录`, 'error');
    return;
  }
  const failed = accounts.filter(
    (account) => healthOf(account) === 'unreachable' || staleReason(account.quota) !== null,
  );
  if (failed.length > 0) {
    const names = failed.map((account) => localPart(account.email)).join('、');
    ui.notify(`部分账号额度刷新失败（${names}），请检查网络或代理`, 'error');
    return;
  }
  if (exitCode !== null && exitCode !== 0) {
    ui.notify('刷新额度没有成功，请检查网络后重试', 'error');
    return;
  }
  ui.notify('已刷新全部账号额度', 'success');
}

export const useAccounts = create<AccountsState>()((set, get) => {
  let manualRefresh = false;
  let yieldedRefresh = false;
  let yieldRetryTimer: ReturnType<typeof setTimeout> | null = null;
  let reloadInFlight: Promise<void> | null = null;
  let reloadQueued = false;
  let lastProgressReloadAt = 0;

  const PROGRESS_RELOAD_THROTTLE_MS = 1500;

  const clearYieldRetry = () => {
    if (yieldRetryTimer !== null) {
      clearTimeout(yieldRetryTimer);
      yieldRetryTimer = null;
    }
  };

  const syncTrayWith = (snapshot: AccountsSnapshot | null) => {
    if (!snapshot) return;
    const updateVersion = useUi.getState().updateState?.update.version;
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

  const runRefresh = async (force: boolean, bypassCooldown: boolean, email?: string, quiet = false) => {
    const { refresh, snapshot, refreshedAt } = get();
    if (refresh) return;
    if (!force) {
      if (!isWindowActive()) return;
      const nowMs = Date.now();
      const ready = bypassCooldown
        ? snapshot === null || (snapshot.accounts.length > 0 && hasDueAccount(snapshot, nowMs))
        : needsAutoRefresh(snapshot, refreshedAt, nowMs);
      if (!ready) return;
    }
    clearYieldRetry();
    manualRefresh = force && !quiet;
    yieldedRefresh = false;
    set({
      refresh:
        email === undefined
          ? { position: 0, total: 0 }
          : { position: 0, total: 0, targetEmail: email },
    });
    try {
      await (email === undefined
        ? getBridge().startRefresh(force)
        : getBridge().startRefresh(force, email));
    } catch (error) {
      manualRefresh = false;
      yieldedRefresh = false;
      set({ refresh: null });
      useUi.getState().notify(errorMessage(error), 'error');
    }
  };

  return {
    snapshot: null,
    colors: loadColors(),
    refresh: null,
    refreshedAt: 0,
    discovered: [],
    importing: false,

    load: async () => {
      apply(await getBridge().accounts());
      void get().discover();
    },

    reload: async () => {
      if (reloadInFlight !== null) {
        reloadQueued = true;
        return reloadInFlight;
      }
      const run = (async () => {
        try {
          apply(await getBridge().accounts());
        } catch (error) {
          useUi.getState().notify(errorMessage(error), 'error');
        }
      })();
      reloadInFlight = run;
      try {
        await run;
      } finally {
        reloadInFlight = null;
      }
      if (reloadQueued) {
        reloadQueued = false;
        await get().reload();
      }
    },

    refreshQuota: (force = false, email, quiet = false) => runRefresh(force, false, email, quiet),

    handleRefresh: (event) => {
      switch (event.event) {
        case 'progress': {
          set((state) => ({
            refresh: {
              position: event.position,
              total: event.total,
              ...(state.refresh?.targetEmail ? { targetEmail: state.refresh.targetEmail } : {}),
            },
          }));
          const now = Date.now();
          if (now - lastProgressReloadAt >= PROGRESS_RELOAD_THROTTLE_MS) {
            lastProgressReloadAt = now;
            void get().reload();
          }
          break;
        }
        case 'yielded':
          yieldedRefresh = true;
          clearYieldRetry();
          yieldRetryTimer = setTimeout(() => {
            yieldRetryTimer = null;
            if (isWindowActive()) void runRefresh(false, true);
          }, RETRY_AFTER_YIELD_MS);
          break;
        case 'exit': {
          const wasManual = manualRefresh;
          const wasYielded = yieldedRefresh;
          manualRefresh = false;
          yieldedRefresh = false;
          set(wasYielded ? { refresh: null } : { refresh: null, refreshedAt: Date.now() });
          void get()
            .reload()
            .then(() => {
              if (!wasManual) return;
              const accounts = get().snapshot?.accounts ?? [];
              reportRefreshOutcome(accounts, event.code);
            });
          break;
        }
        case 'done':
          break;
      }
    },

    remove: async (email) => {
      await get().removeMany([email]);
    },

    removeMany: async (emails) => {
      if (emails.length === 0) return false;
      try {
        await getBridge().removeAccounts([...emails]);
        await get().reload();
        void get().discover();
        return true;
      } catch (error) {
        useUi.getState().notify(errorMessage(error), 'error');
        return false;
      }
    },

    setMeta: async (email, tags, note, country) => {
      try {
        await getBridge().setAccountMeta(email, tags, note, country);
        await get().reload();
        return true;
      } catch (error) {
        useUi.getState().notify(errorMessage(error), 'error');
        return false;
      }
    },

    openCountryPage: async (email) => {
      try {
        await getBridge().openUrl(countryPageUrl(email));
      } catch {
        useUi.getState().notify('没能打开链接', 'error');
      }
    },

    checkCountry: async (email) => {
      const bridge = getBridge();
      if (!bridge.checkAccountCountry) {
        await get().openCountryPage(email);
        return;
      }
      try {
        await bridge.checkAccountCountry(email);
      } catch (error) {
        useUi.getState().notify(errorMessage(error), 'error');
      }
    },

    applyDetectedCountry: async (email, country) => {
      const current = accountOf(get().snapshot, email);
      if (!current) return;
      const saved = await get().setMeta(email, current.tags ?? [], current.note ?? '', country);
      if (saved) {
        useUi.getState().notify(`已检测到 ${email} 的归属地：${regionLabel(country)}`, 'success');
      }
    },

    discover: async () => {
      try {
        set({ discovered: await getBridge().discoverAccounts() });
      } catch {
        // Discovery is a convenience; the accounts themselves are unaffected.
      }
    },

    importDiscovered: async (emails) => {
      if (get().importing) return;
      set({ importing: true });
      const ui = useUi.getState();
      try {
        const imported = await getBridge().importAccounts(emails);
        await get().reload();
        await get().discover();
        if (imported.length === 0) {
          ui.notify('没有需要导入的账号', 'info');
        } else {
          ui.notify(`已导入 ${String(imported.length)} 个账号`, 'success');
          void get().refreshQuota(true);
        }
      } catch (error) {
        ui.notify(errorMessage(error), 'error');
      } finally {
        set({ importing: false });
      }
    },

    syncTray: () => {
      syncTrayWith(get().snapshot);
    },
  };
});
