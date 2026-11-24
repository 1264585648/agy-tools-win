import { describe, expect, it } from 'vitest';
import { account, sampleSnapshot } from '../bridge/mock-data';
import { traySummary } from './tray';

const NOW = Date.parse('2026-11-18T00:00:00Z');

describe('traySummary', () => {
  it('formats active slot, tiers, quotas, and unavailable accounts', () => {
    const snapshot = sampleSnapshot();
    snapshot.accounts.push(account('erin@gmail.com', { quota: { state: 'unsupported_region' } }));

    const summary = traySummary(snapshot, NOW);

    expect(summary.slot_label).toBe('当前槽位：alice@gmail.com (Ultra)');
    expect(summary.lines).toEqual([
      '● alice@gmail.com (Ultra) · G 78% · C 100%',
      '○ bob.work@gmail.com (Pro) · G 12% · C 54%',
      '○ carol@gmail.com (Free) · G 100% · C 8%',
      '× dave@gmail.com (Pro) · 需要重新登录',
      '× erin@gmail.com · 地区受限',
    ]);
  });

  it('handles signed-out slot, empty account list, and optional update label', () => {
    expect(traySummary({ slot_email: null, accounts: [] }, NOW, '1.1.0')).toEqual({
      slot_label: '当前槽位：未登录',
      lines: [],
      update_label: '发现新版本 v1.1.0',
    });
  });
});
