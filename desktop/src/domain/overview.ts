/**
 * Reading the whole account list at a glance: which accounts match a search or filter, and
 * the numbers the dashboard leads with.
 *
 * [INPUT]
 * - domain/quota::FAMILIES, healthOf, LOW_PCT, remaining, selectable (POS: 额度读取)
 * - domain/types::Account, Family (POS: 领域类型)
 * [OUTPUT]
 * - AccountFilter / FILTER_LABELS: 账号列表筛选
 * - filterAccounts: 按关键字与筛选条件过滤账号
 * - Overview / overview: 仪表盘统计与各家族推荐账号
 * [POS] 账号总览。账号列表的筛选规则与仪表盘的汇总数字。
 */

import { FAMILIES, LOW_PCT, healthOf, remaining, selectable } from './quota';
import type { Account, Family } from './types';

export type AccountFilter = 'all' | 'usable' | 'low' | 'problem';

export const FILTER_LABELS: Record<AccountFilter, string> = {
  all: '全部',
  usable: '可用',
  low: '额度低',
  problem: '异常',
};

function isLow(account: Account, now: number): boolean {
  if (healthOf(account) !== 'ok') return false;
  const left = remaining(account.quota, null, now);
  return left !== null && left < LOW_PCT;
}

function matches(account: Account, filter: AccountFilter, now: number): boolean {
  switch (filter) {
    case 'all':
      return true;
    case 'usable':
      return healthOf(account) === 'ok' && !isLow(account, now);
    case 'low':
      return isLow(account, now);
    case 'problem':
      return healthOf(account) !== 'ok' && healthOf(account) !== 'pending';
  }
}

export function filterAccounts(
  accounts: readonly Account[],
  query: string,
  filter: AccountFilter,
  now: number,
): Account[] {
  const needle = query.trim().toLowerCase();
  return accounts.filter(
    (account) =>
      (needle === '' || account.email.toLowerCase().includes(needle)) &&
      matches(account, filter, now),
  );
}

export interface FamilyOverview {
  /** Mean share left across accounts that report it; null when none does. */
  average: number | null;
  /** The account with the most left, and how much. */
  best: { account: Account; pct: number } | null;
}

export interface Overview {
  total: number;
  usable: number;
  low: number;
  problem: number;
  families: Record<Family, FamilyOverview>;
}

function familyOverview(accounts: readonly Account[], family: Family, now: number): FamilyOverview {
  let best: FamilyOverview['best'] = null;
  const pcts: number[] = [];
  for (const account of accounts) {
    if (!selectable(account) || healthOf(account) !== 'ok') continue;
    const pct = remaining(account.quota, family, now);
    if (pct === null) continue;
    pcts.push(pct);
    if (best === null || pct > best.pct) best = { account, pct };
  }
  const average = pcts.length > 0 ? Math.round(pcts.reduce((sum, pct) => sum + pct, 0) / pcts.length) : null;
  return { average, best };
}

export function overview(accounts: readonly Account[], now: number): Overview {
  const families = Object.fromEntries(
    FAMILIES.map((family) => [family, familyOverview(accounts, family, now)]),
  ) as Record<Family, FamilyOverview>;
  return {
    total: accounts.length,
    usable: accounts.filter((account) => matches(account, 'usable', now)).length,
    low: accounts.filter((account) => isLow(account, now)).length,
    problem: accounts.filter((account) => matches(account, 'problem', now)).length,
    families,
  };
}
