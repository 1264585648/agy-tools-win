/**
 * Checks GitHub Releases for a newer version without blocking startup.
 *
 * [INPUT]
 * - ../../package.json::version (POS: 当前应用版本)
 * [OUTPUT]
 * - ReleaseUpdate / UPGRADE_COMMAND / isNewerVersion / checkLatestRelease
 * [POS] 更新检查。后台静默对比 GitHub 最新 Release 版本，有新版本时提供详情页与一键升级命令。
 */

import pkg from '../../package.json';

export interface ReleaseUpdate {
  version: string;
  url: string;
  download_url?: string | null;
  sha256?: string | null;
}

export const CURRENT_VERSION = pkg.version;
export const RELEASES_API_URL = 'https://api.github.com/repos/lyleway/agy-tools/releases/latest';
export const UPDATE_CHECK_INTERVAL_MS = 6 * 3_600_000;
export const UPDATE_FOCUS_COOLDOWN_MS = 30 * 60_000;

function parseSemver(raw: string): [number, number, number] | null {
  const cleaned = raw.trim().replace(/^v/i, '').split('-')[0] ?? '';
  const parts = cleaned.split('.');
  if (parts.length < 2 || parts.length > 3) return null;
  const nums = parts.map((part) => (/^\d+$/.test(part) ? Number(part) : NaN));
  if (nums.some(Number.isNaN)) return null;
  return [nums[0] ?? 0, nums[1] ?? 0, nums[2] ?? 0];
}

/** Whether `candidate` is strictly newer than `current` (semver major.minor.patch). */
export function isNewerVersion(current: string, candidate: string): boolean {
  const cur = parseSemver(current);
  const next = parseSemver(candidate);
  if (!cur || !next) return false;
  for (let i = 0; i < 3; i++) {
    const a = cur[i] ?? 0;
    const b = next[i] ?? 0;
    if (b !== a) return b > a;
  }
  return false;
}

export async function checkLatestRelease(
  fetcher: typeof fetch = fetch,
  currentVersion: string = CURRENT_VERSION,
): Promise<ReleaseUpdate | null> {
  try {
    const signal = typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(5000) : undefined;
    const response = await fetcher(RELEASES_API_URL, {
      headers: { Accept: 'application/vnd.github+json' },
      ...(signal ? { signal } : {}),
    });
    if (!response.ok) return null;
    const data: unknown = await response.json();
    if (typeof data !== 'object' || data === null) return null;
    const record = data as Record<string, unknown>;
    const tag = typeof record['tag_name'] === 'string' ? record['tag_name'] : '';
    const url = typeof record['html_url'] === 'string' ? record['html_url'] : '';
    const version = tag.trim().replace(/^v/i, '');
    if (version === '' || url === '' || !isNewerVersion(currentVersion, version)) {
      return null;
    }
    return { version, url };
  } catch {
    return null;
  }
}
