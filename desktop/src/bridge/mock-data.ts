// Sample data for the simulated bridge: shaped like the core's answers.

import type { Account, AccountsSnapshot, Model, ModelGroups, Quota, QuotaKey } from '../domain/types';

const HOUR = 3_600_000;

function iso(offsetMs: number): string {
  return new Date(Date.now() + offsetMs).toISOString();
}

/** What agy lists for an ordinary account, and for one that also gets the Gemini 4 models. */
export const STANDARD_MODELS: ModelGroups = {
  gemini: ['Gemini 3.8 Flash'],
  claude: ['Claude Sonnet 4.6', 'Claude Opus 4.6', 'GPT-OSS 120B'],
};
export const GEMINI_4_MODELS: ModelGroups = {
  gemini: ['Gemini 4 Neon', 'Gemini 4 Hydrogen', 'Orchestrator (Neon)', 'Gemini 3.8 Flash'],
  claude: ['Claude Opus 5.5', 'Claude Sonnet 5.5', 'GPT-OSS 120B'],
};

export function quotaOf(pcts: Record<QuotaKey, number>, models: ModelGroups = STANDARD_MODELS): Quota {
  const resets: Record<QuotaKey, number> = {
    g5: 2.3 * HOUR,
    c5: 3.1 * HOUR,
    gw: 52 * HOUR,
    cw: 52 * HOUR,
  };
  const buckets = Object.fromEntries(
    (Object.keys(pcts) as QuotaKey[]).map((key) => [
      key,
      { pct: pcts[key], reset: iso(resets[key]) },
    ]),
  );
  return { state: 'ok', checked_at: Date.now() / 1000 - 240, buckets, models };
}

export function account(email: string, overrides: Partial<Account> = {}): Account {
  return {
    email,
    auth_method: 'consumer',
    has_login: true,
    in_rotation: true,
    quota: quotaOf({ gw: 100, g5: 100, cw: 100, c5: 100 }),
    ...overrides,
  };
}

export function sampleSnapshot(): AccountsSnapshot {
  return {
    slot_email: 'alice@gmail.com',
    accounts: [
      account('alice@gmail.com', {
        quota: quotaOf({ gw: 92, g5: 78, cw: 100, c5: 100 }, GEMINI_4_MODELS),
      }),
      account('bob.work@gmail.com', { quota: quotaOf({ gw: 41, g5: 12, cw: 66, c5: 54 }) }),
      account('carol@gmail.com', {
        in_rotation: false,
        quota: quotaOf({ gw: 100, g5: 100, cw: 23, c5: 8 }),
      }),
      account('dave@gmail.com', { quota: { state: 'auth_failed' } }),
    ],
  };
}

export const SAMPLE_MODELS: Model[] = [
  { id: 'gemini-3.8-flash-high', name: 'Gemini 3.8 Flash (High)' },
  { id: 'gemini-3.8-flash-medium', name: 'Gemini 3.8 Flash (Medium)' },
  { id: 'gemini-3.8-flash-low', name: 'Gemini 3.8 Flash (Low)' },
  { id: 'claude-sonnet-4-6', name: 'Claude Sonnet 4.6 (Thinking)' },
  { id: 'claude-opus-4-6-thinking', name: 'Claude Opus 4.6 (Thinking)' },
  { id: 'gpt-oss-120b-medium', name: 'GPT-OSS 120B (Medium)' },
];
