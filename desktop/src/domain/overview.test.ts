import { describe, expect, it } from 'vitest';
import { account, quotaOf, sampleSnapshot } from '../bridge/mock-data';
import { filterAccounts, overview } from './overview';

const now = Date.now();
const emails = (list: { email: string }[]) => list.map((item) => item.email);

describe('filterAccounts', () => {
  const accounts = sampleSnapshot().accounts;

  it('matches the e-mail case-insensitively', () => {
    expect(emails(filterAccounts(accounts, '  BOB ', 'all', now))).toEqual(['bob.work@gmail.com']);
  });

  it('tells usable, low and problem accounts apart', () => {
    expect(emails(filterAccounts(accounts, '', 'usable', now))).toEqual(['alice@gmail.com']);
    expect(emails(filterAccounts(accounts, '', 'low', now))).toEqual(['bob.work@gmail.com', 'carol@gmail.com']);
    expect(emails(filterAccounts(accounts, '', 'problem', now))).toEqual(['dave@gmail.com']);
  });

  it('counts an account still waiting for its quota as neither usable nor a problem', () => {
    const waiting = [account('new@gmail.com', { quota: { state: 'unknown' } })];
    expect(filterAccounts(waiting, '', 'usable', now)).toEqual([]);
    expect(filterAccounts(waiting, '', 'problem', now)).toEqual([]);
  });
});

describe('overview', () => {
  it('counts accounts and recommends the one with the most left per family', () => {
    const stats = overview(sampleSnapshot().accounts, now);

    expect([stats.total, stats.usable, stats.low, stats.problem]).toEqual([4, 1, 2, 1]);
    expect(stats.families.gemini.best?.account.email).toBe('carol@gmail.com');
    expect(stats.families.gemini.best?.pct).toBe(100);
    expect(stats.families.claude.best?.account.email).toBe('alice@gmail.com');
    // Gemini: alice 78, bob 12, carol 100 → 63
    expect(stats.families.gemini.average).toBe(63);
  });

  it('has nothing to recommend without a usable account', () => {
    const stats = overview([account('x@gmail.com', { quota: { state: 'auth_failed' } })], now);
    expect(stats.families.gemini).toEqual({ average: null, best: null });
  });

  it('ignores accounts whose numbers are missing', () => {
    const partial = account('p@gmail.com', { quota: quotaOf({ gw: 50, g5: -1, cw: 50, c5: 50 }) });
    expect(overview([partial], now).families.gemini.average).toBeNull();
  });
});
