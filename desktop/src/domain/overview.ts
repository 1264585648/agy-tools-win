/**
 * Reading the whole account list at a glance: which accounts match a search or filter, and
 * the numbers the dashboard leads with.
 *
 * [INPUT]
 * - domain/quota::FAMILIES, healthOf, LOW_PCT, remaining, selectable (POS: 额度读取)
 * - domain/types::Account, Family (POS: 领域类型)
 * [OUTPUT]
 * - AccountFilter / FILTER_LABELS: 账号列表筛选
 * - filterAccounts: 按关键字（邮箱、标签、备注）与筛选条件过滤账号
 * - AccountSort / SORT_LABELS / sortAccounts: 账号排序
 * - Overview / overview: 仪表盘统计与各家族推荐账号
 * [POS] 账号总览。账号列表的筛选规则与仪表盘的汇总数字。
 */

import { FAMILIES, LOW_PCT, healthOf, remaining, selectable } from './quota';
import { regionLabel } from './region';
import type { Account, Family } from './types';

export type AccountFilter = 'all' | 'usable' | 'low' | 'problem';

export const FILTER_LABELS: Record<AccountFilter, string> = {
  all: '全部',
  usable: '可用',
  low: '额度低',
  problem: '异常',
};

export type TierFilter = 'all' | 'ultra' | 'pro' | 'free';

export const TIER_FILTER_LABELS: Record<TierFilter, string> = {
  all: '全部等级',
  ultra: 'Ultra',
  pro: 'Pro',
  free: 'Free',
};

function matchesTier(account: Account, tier: TierFilter): boolean {
  if (tier === 'all') return true;
  const text = `${account.tier?.id ?? ''} ${account.tier?.name ?? ''}`.toLowerCase();
  return text.includes(tier);
}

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
  tierFilter: TierFilter = 'all',
): Account[] {
  const needle = query.trim().toLowerCase();
  const found = (account: Account) =>
    [
      account.email,
      account.country ?? '',
      regionLabel(account.country),
      account.note ?? '',
      ...(account.tags ?? []),
    ].some((text) => text.toLowerCase().includes(needle));
  return accounts.filter(
    (account) =>
      (needle === '' || found(account)) &&
      matches(account, filter, now) &&
      matchesTier(account, tierFilter),
  );
}

export type AccountSort = 'list' | 'left' | 'gemini' | 'claude' | 'tier' | 'email';

export const SORT_LABELS: Record<AccountSort, string> = {
  list: '添加顺序',
  left: '剩余额度',
  gemini: 'Gemini 剩余',
  claude: 'Claude 剩余',
  tier: '会员等级',
  email: '邮箱',
};

const TIER_RANK: Record<string, number> = { ultra: 0, pro: 1, free: 2 };

function tierRank(account: Account): number {
  const name = `${account.tier?.id ?? ''} ${account.tier?.name ?? ''}`.toLowerCase();
  const key = Object.keys(TIER_RANK).find((tier) => name.includes(tier));
  return key === undefined ? 3 : (TIER_RANK[key] ?? 3);
}

/** Most left first for the quota orders; accounts without numbers go last. Stable otherwise. */
export function sortAccounts(accounts: readonly Account[], by: AccountSort, now: number): Account[] {
  const left = (account: Account, family: Family | null) =>
    healthOf(account) === 'ok' ? (remaining(account.quota, family, now) ?? -1) : -2;
  const keyed = accounts.map((account, index) => ({ account, index }));
  const compare = (a: Account, b: Account): number => {
    switch (by) {
      case 'list':
        return 0;
      case 'left':
        return left(b, null) - left(a, null);
      case 'gemini':
        return left(b, 'gemini') - left(a, 'gemini');
      case 'claude':
        return left(b, 'claude') - left(a, 'claude');
      case 'tier':
        return tierRank(a) - tierRank(b);
      case 'email':
        return a.email.localeCompare(b.email);
    }
  };
  return keyed
    .sort((x, y) => compare(x.account, y.account) || x.index - y.index)
    .map(({ account }) => account);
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
