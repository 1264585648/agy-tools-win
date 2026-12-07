/**
 * What Google said about where an account is served, and where Google itself names the country.
 *
 * [INPUT]
 * - domain/quota::Tone (POS: 额度读取)
 * - domain/types::Account (POS: 领域类型)
 * [OUTPUT]
 * - regionOf / regionLabel / accountRegionDisplay / countryPageUrl / latestEgressRegion:
 *   地区判定、国家名称、账号地区展示、国家页面地址与最近出口 IP 地区
 * - REGION_MARK / RESTRICTED_NOTE: 地区标记与受限说明文案
 * [POS] 账号地区。Google 对账号所在地区的判定、地区码到中文国家名的映射、Google 自己说明所属国家
 *       的页面地址，以及最近探测到的当前出口 IP 地区。
 */

import type { Tone } from './quota';
import type { Account } from './types';

/** Google's verdict on the account's location; unknown until a quota answer carries one. */
export type Region = 'supported' | 'restricted' | 'unknown';

export const REGION_MARK: Record<Exclude<Region, 'unknown'>, { label: string; tone: Tone }> = {
  supported: { label: '地区可用', tone: 'good' },
  restricted: { label: '地区受限', tone: 'warn' },
};

/** Says whose verdict this is: agy reports the refusal, never the country behind it. */
export const RESTRICTED_NOTE = 'Google 判定该账号所在地区暂不支持 Antigravity。';

const COUNTRY_PAGE =
  'https://policies.google.com/country-association-form?source=policies-site&pageId=none';

let regionNames: Intl.DisplayNames | null | undefined;

function getRegionNames(): Intl.DisplayNames | null {
  if (regionNames !== undefined) return regionNames;
  try {
    regionNames = new Intl.DisplayNames(['zh-CN'], { type: 'region' });
  } catch {
    regionNames = null;
  }
  return regionNames;
}

/** Formats an ISO 3166-1 alpha-2 region code into a readable label, e.g. `US` -> `美国 (US)`. */
export function regionLabel(code?: string): string {
  const normalized = code?.trim().toUpperCase() ?? '';
  if (!normalized) return '';
  if (/^[A-Z]{2}$/.test(normalized)) {
    try {
      const name = getRegionNames()?.of(normalized);
      if (name && name.toUpperCase() !== normalized) return `${name} (${normalized})`;
    } catch {
      // Fall back to raw code below.
    }
  }
  return normalized;
}

export const COMMON_COUNTRIES: readonly { code: string; label: string }[] = [
  { code: 'US', label: '美国 (US)' },
  { code: 'JP', label: '日本 (JP)' },
  { code: 'SG', label: '新加坡 (SG)' },
  { code: 'GB', label: '英国 (GB)' },
  { code: 'DE', label: '德国 (DE)' },
  { code: 'CA', label: '加拿大 (CA)' },
  { code: 'TW', label: '台湾 (TW)' },
  { code: 'HK', label: '香港 (HK)' },
];

export interface AccountRegionView {
  text: string;
  tone: Tone | 'muted';
  title: string;
}

/**
 * What to show in an account's region cell / badge.
 * Never uses `account.region_code`, because Cloud Code `fetchUserInfo.regionCode` reflects
 * the current network egress IP rather than the Google account's own Policy country.
 */
export function accountRegionDisplay(account: Account): AccountRegionView {
  const verdict = regionOf(account);
  const label = regionLabel(account.country);
  if (verdict === 'restricted') {
    return {
      text: label ? `${label} · 受限` : '地区受限',
      tone: 'low',
      title: `${RESTRICTED_NOTE} 点击在浏览器查看 Google 账号所属国家（Policy）`,
    };
  }
  if (label) {
    return {
      text: label,
      tone: verdict === 'supported' ? 'good' : 'muted',
      title: `已记录的账号归属地：${label}。点击在浏览器核验 Google 账号所属国家（Policy）`,
    };
  }
  if (verdict === 'supported') {
    return {
      text: '可用 · 查归属地',
      tone: 'good',
      title: 'Google API 不直接返回账号 Policy 国家，点击在浏览器查看，可在「编辑标签与备注」里记录',
    };
  }
  return {
    text: '查归属地',
    tone: 'muted',
    title: 'Google API 不直接返回账号 Policy 国家，点击在浏览器查看，可在「编辑标签与备注」里记录',
  };
}

/** A quota report means Google accepted the account's location; a refusal names it unsupported. */
export function regionOf({ quota }: Account): Region {
  if (quota.state === 'ok') return 'supported';
  return quota.state === 'unsupported_region' ? 'restricted' : 'unknown';
}

/** Google's page naming the country an account is associated with; `authuser` picks the account. */
export function countryPageUrl(email: string): string {
  return `${COUNTRY_PAGE}&authuser=${encodeURIComponent(email)}`;
}

/**
 * The most recently observed egress IP region across accounts, based on `quota.checked_at`.
 * Egress IP belongs to the current network/proxy rather than an individual account.
 */
export function latestEgressRegion(accounts: readonly Account[]): string | null {
  let latestAt = -Infinity;
  let latestRegion: string | null = null;
  for (const account of accounts) {
    if (!account.region_code) continue;
    const at = account.quota.checked_at ?? 0;
    if (at >= latestAt) {
      latestAt = at;
      latestRegion = account.region_code;
    }
  }
  return latestRegion;
}
