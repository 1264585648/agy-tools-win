/**
 * When the account a client uses is running low, and which account should take over.
 *
 * [INPUT]
 * - domain/quota::healthOf, remaining, selectable (POS: 额度读取)
 * - domain/types::Account, Family (POS: 领域类型)
 * [OUTPUT]
 * - Watch: 关注的额度（Gemini / Claude / 两者取低）
 * - watchedPct: 账号在关注额度上的剩余百分比
 * - isLow: 是否低于阈值
 * - bestReplacement: 最适合接替的账号
 * [POS] 低额度判定。判断当前账号是否额度不足，并选出剩余最多、且高于阈值的可用账号接替。
 */

import { healthOf, remaining, selectable } from './quota';
import type { Account, Family } from './types';

export type Watch = Family | 'both';

/** Share left on what the user watches; `both` takes the lower of the two families. */
export function watchedPct(account: Account, watch: Watch, now: number): number | null {
  if (healthOf(account) !== 'ok') return null;
  return remaining(account.quota, watch === 'both' ? null : watch, now);
}

export function isLow(account: Account, watch: Watch, threshold: number, now: number): boolean {
  const pct = watchedPct(account, watch, now);
  return pct !== null && pct < threshold;
}

/** The usable account, other than `current`, with the most left; it must be above the threshold. */
export function bestReplacement(
  accounts: readonly Account[],
  current: string,
  watch: Watch,
  threshold: number,
  now: number,
): { account: Account; pct: number } | null {
  let best: { account: Account; pct: number } | null = null;
  for (const account of accounts) {
    if (account.email === current || !selectable(account)) continue;
    const pct = watchedPct(account, watch, now);
    if (pct === null || pct < threshold) continue;
    if (best === null || pct > best.pct) best = { account, pct };
  }
  return best;
}
