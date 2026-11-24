import { describe, expect, it, vi } from 'vitest';
import { checkLatestRelease, isNewerVersion } from './updateCheck';

describe('isNewerVersion', () => {
  it('detects strictly newer semver releases', () => {
    expect(isNewerVersion('1.0.0', 'v1.0.1')).toBe(true);
    expect(isNewerVersion('1.0.0', '1.1.0')).toBe(true);
    expect(isNewerVersion('1.9.0', '1.10.0')).toBe(true);
    expect(isNewerVersion('1.0.0', 'v1.0.0')).toBe(false);
    expect(isNewerVersion('1.2.0', '1.1.9')).toBe(false);
    expect(isNewerVersion('1.0.0', 'invalid')).toBe(false);
  });
});

describe('checkLatestRelease', () => {
  it('returns the release when GitHub reports a newer tag', async () => {
    const fetcher = vi.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          tag_name: 'v1.2.0',
          html_url: 'https://github.com/Pursue-LLL/agy-tools/releases/tag/v1.2.0',
        }),
    }) as unknown as typeof fetch;

    await expect(checkLatestRelease(fetcher, '1.0.0')).resolves.toEqual({
      version: '1.2.0',
      url: 'https://github.com/Pursue-LLL/agy-tools/releases/tag/v1.2.0',
    });
  });

  it('returns null silently on same version, non-ok response, or network failure', async () => {
    const same = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ tag_name: 'v1.0.0', html_url: 'https://example.com' }),
    }) as unknown as typeof fetch;
    await expect(checkLatestRelease(same, '1.0.0')).resolves.toBeNull();

    const fail = vi.fn().mockRejectedValue(new Error('offline')) as unknown as typeof fetch;
    await expect(checkLatestRelease(fail, '1.0.0')).resolves.toBeNull();
  });
});
