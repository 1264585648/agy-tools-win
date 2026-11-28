/**
 * Keeping an eye on the account the switch target uses: checks its quota on a schedule (even
 * while the window is in the background, since the user is working in the client), says so when
 * it runs low, and — when the user asked for it — switches to the account with the most left.
 *
 * Guard rails: nothing is judged while a refresh is still writing numbers; only accounts whose
 * quota was checked recently can take over; a failed switch is retried only after a pause, and
 * after an automatic switch there is a cool-down so two low accounts cannot bounce back and forth.
 *
 * [INPUT]
 * - domain/format::localPart (POS: 文案格式化)
 * - domain/lowQuota::bestReplacement, isLow, watchedPct (POS: 低额度判定)
 * - domain/types::Account (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ide::currentEmailOf, useIde (POS: 客户端与 IDE 启动)
 * - state/settings::useSettings (POS: 用户设置)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - checkLowQuota: 检查一次当前账号（提醒 / 自动切换）
 * - startLowQuotaWatcher: 启动定时检查与快照监听，返回停止函数
 * - resetLowQuotaMemory: 忘掉提醒与切换记录（测试用）
 * - FRESH_MS / RETRY_MS / COOLDOWN_MS: 候选账号数据新鲜度、失败重试间隔、自动切换冷却
 * [POS] 低额度看护。定时刷新当前账号额度，低于阈值时提醒，开启自动切换时换到剩余最多的账号。
 */

import { localPart } from '../domain/format';
import { bestReplacement, isLow, watchedPct } from '../domain/lowQuota';
import type { Account } from '../domain/types';
import { useAccounts } from './accounts';
import { currentEmailOf, useIde } from './ide';
import { useSettings } from './settings';
import { useUi } from './ui';

/** A candidate's numbers must be at most this old to be trusted with taking over. */
export const FRESH_MS = 30 * 60_000;
/** After a switch that did not go through, wait this long before trying again. */
export const RETRY_MS = 5 * 60_000;
/** After an automatic switch, no other automatic switch for this long. */
export const COOLDOWN_MS = 10 * 60_000;

/** Accounts the user was already told about; forgotten once they recover. */
const alerted = new Set<string>();
/** When an automatic switch away from an account was last tried. */
const attempted = new Map<string, number>();
let lastAutoSwitchAt = 0;
let switching = false;

export function resetLowQuotaMemory(): void {
  alerted.clear();
  attempted.clear();
  lastAutoSwitchAt = 0;
  switching = false;
}

interface Situation {
  accounts: readonly Account[];
  current: Account;
}

/** The current account when it is low; forgets accounts that have recovered. */
function lowCurrent(now: number): Situation | null {
  const settings = useSettings.getState();
  const snapshot = useAccounts.getState().snapshot;
  if (!snapshot) return null;
  for (const email of [...alerted, ...attempted.keys()]) {
    const item = snapshot.accounts.find((candidate) => candidate.email === email);
    if (!item || !isLow(item, settings.watchFamily, settings.lowQuotaPct, now)) {
      alerted.delete(email);
      attempted.delete(email);
    }
  }
  const email = currentEmailOf(snapshot.clients, settings.switchTarget);
  const current = snapshot.accounts.find((item) => item.email === email);
  if (!current || !isLow(current, settings.watchFamily, settings.lowQuotaPct, now)) return null;
  return { accounts: snapshot.accounts, current };
}

function alertOnce(account: Account, message: string): void {
  if (alerted.has(account.email)) return;
  alerted.add(account.email);
  useUi.getState().notify(message, 'error');
}

const recentlyChecked = (account: Account, now: number) =>
  (account.quota.checked_at ?? 0) * 1000 >= now - FRESH_MS;

export async function checkLowQuota(now: number = Date.now()): Promise<void> {
  const settings = useSettings.getState();
  if (!settings.alertLow && !settings.autoSwitch) return;
  if (switching || useAccounts.getState().refresh !== null) return;
  const found = lowCurrent(now);
  if (!found) return;
  const name = localPart(found.current.email);
  const pct = watchedPct(found.current, settings.watchFamily, now) ?? 0;

  if (!settings.autoSwitch) {
    alertOnce(found.current, `当前账号 ${name} 额度只剩 ${String(pct)}%，可以切换到其它账号`);
    return;
  }
  if (now - lastAutoSwitchAt < COOLDOWN_MS) return;
  if (now - (attempted.get(found.current.email) ?? -Infinity) < RETRY_MS) return;

  switching = true;
  try {
    // Another window (the tray) may have switched meanwhile: decide on the latest state.
    await useAccounts.getState().reload();
    const latest = lowCurrent(now);
    if (!latest) return;
    const fresh = latest.accounts.filter((account) => recentlyChecked(account, now));
    const next = bestReplacement(fresh, latest.current.email, settings.watchFamily, settings.lowQuotaPct, now);
    if (next === null) {
      alertOnce(latest.current, `当前账号 ${name} 额度只剩 ${String(pct)}%，没有额度更多的账号可以切换`);
      return;
    }
    attempted.set(latest.current.email, now);
    // A running client is switched in place; one that is closed is only re-pointed.
    const done = await useIde.getState().switchTo(next.account.email, { launch: false, quiet: true });
    if (!done) return; // the reason was already shown; tried again after RETRY_MS
    lastAutoSwitchAt = now;
    alerted.add(latest.current.email);
    useUi
      .getState()
      .notify(`${name} 额度只剩 ${String(pct)}%，已自动切换到 ${localPart(next.account.email)}（剩余 ${String(next.pct)}%）`, 'success');
  } finally {
    switching = false;
  }
}

/** Starts the schedule; follows changes to the settings and to the account snapshot. */
export function startLowQuotaWatcher(): () => void {
  let timer: ReturnType<typeof setInterval> | null = null;
  const tick = () => {
    const settings = useSettings.getState();
    if (!settings.alertLow && !settings.autoSwitch) return;
    if (useUi.getState().boot.phase !== 'ready') return;
    const current = currentEmailOf(useAccounts.getState().snapshot?.clients, settings.switchTarget);
    if (current !== '') void useAccounts.getState().refreshQuota(true, current, true);
  };
  const schedule = () => {
    if (timer !== null) clearInterval(timer);
    timer = null;
    const minutes = useSettings.getState().refreshMinutes;
    if (minutes > 0) timer = setInterval(tick, minutes * 60_000);
  };
  schedule();
  const stopSettings = useSettings.subscribe((state, previous) => {
    if (state.refreshMinutes !== previous.refreshMinutes) schedule();
    if (state.lowQuotaPct !== previous.lowQuotaPct || state.watchFamily !== previous.watchFamily) {
      alerted.clear();
    }
    void checkLowQuota();
  });
  const stopAccounts = useAccounts.subscribe((state, previous) => {
    // Judge once a refresh has finished, not on every partial reload while it runs.
    if (state.snapshot !== previous.snapshot || (previous.refresh !== null && state.refresh === null)) {
      void checkLowQuota();
    }
  });
  return () => {
    if (timer !== null) clearInterval(timer);
    stopSettings();
    stopAccounts();
  };
}
