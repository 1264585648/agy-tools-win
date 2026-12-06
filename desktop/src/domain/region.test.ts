import { describe, expect, it } from 'vitest';
import { account } from '../bridge/mock-data';
import { accountRegionDisplay, countryPageUrl, latestEgressRegion, regionLabel, regionOf } from './region';
import type { Quota } from './types';

describe('regionOf', () => {
  const regionWhen = (state: Quota['state']) => regionOf(account('a', { quota: { state } }));

  it('takes Google’s verdict from the quota answer', () => {
    expect(regionWhen('ok')).toBe('supported');
    expect(regionWhen('unsupported_region')).toBe('restricted');
  });

  it('claims nothing when the answer is about something else', () => {
    const others = ['unknown', 'ineligible', 'no_keychain', 'auth_failed', 'timeout', 'error', 'parse_err'] as const;
    for (const state of others) expect(regionWhen(state), state).toBe('unknown');
  });
});

describe('countryPageUrl', () => {
  it('opens Google’s country page for the account, with the address escaped', () => {
    const url = new URL(countryPageUrl('a+b@gmail.com'));

    expect(`${url.origin}${url.pathname}`).toBe('https://policies.google.com/country-association-form');
    expect(url.searchParams.get('authuser')).toBe('a+b@gmail.com');
  });
});

describe('latestEgressRegion', () => {
  it('picks the region_code from the most recently checked account', () => {
    const older = account('a@gmail.com', {
      region_code: 'TW',
      quota: { state: 'ok', checked_at: 100 },
    });
    const newer = account('b@gmail.com', {
      region_code: 'US',
      quota: { state: 'ok', checked_at: 200 },
    });
    const noRegion = account('c@gmail.com', {
      quota: { state: 'ok', checked_at: 300 },
    });

    expect(latestEgressRegion([newer, older, noRegion])).toBe('US');
    expect(latestEgressRegion([older, newer, noRegion])).toBe('US');
  });

  it('returns null when no account reports a region_code', () => {
    expect(latestEgressRegion([account('a@gmail.com')])).toBeNull();
    expect(latestEgressRegion([])).toBeNull();
  });
});

describe('regionLabel & accountRegionDisplay', () => {
  it('formats ISO region codes and falls back cleanly', () => {
    expect(regionLabel('us')).toContain('US');
    expect(regionLabel('')).toBe('');
    expect(regionLabel(undefined)).toBe('');
  });

  it('describes restricted, detected, and unknown regions', () => {
    const restricted = accountRegionDisplay(
      account('a@gmail.com', { region_code: 'HK', quota: { state: 'unsupported_region' } }),
    );
    expect(restricted.tone).toBe('low');
    expect(restricted.text).toContain('受限');

    const ok = accountRegionDisplay(account('b@gmail.com', { region_code: 'US', quota: { state: 'ok' } }));
    expect(ok.tone).toBe('good');
    expect(ok.text).toContain('US');

    const unknown = accountRegionDisplay(account('c@gmail.com', { quota: { state: 'unknown' } }));
    expect(unknown.tone).toBe('muted');
    expect(unknown.text).toBe('查看地区');
  });
});
