import { describe, expect, it } from 'vitest';
import { tierMark } from './tier';

describe('tierMark', () => {
  it('returns null when tier is absent or blank', () => {
    expect(tierMark(undefined)).toBeNull();
    expect(tierMark({ id: '', name: '' })).toBeNull();
  });

  it('classifies Ultra, Pro, and Free tiers', () => {
    expect(tierMark({ id: 'g1-ultra-tier', name: 'Google AI Ultra' })).toEqual({
      kind: 'ultra',
      label: 'Ultra',
    });
    expect(tierMark({ id: 'g1-pro-tier', name: 'Google AI Pro' })).toEqual({
      kind: 'pro',
      label: 'Pro',
    });
    expect(tierMark({ id: 'free-tier', name: 'Antigravity' })).toEqual({
      kind: 'free',
      label: 'Free',
    });
  });
});
