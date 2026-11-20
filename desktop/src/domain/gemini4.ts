// Which accounts can use the Gemini 4 models. What an account may use is not the same for
// every account, so it is read from the models agy lets that account alone select.

import { listed } from './catalog';
import type { Account, Family } from './types';

// Matches both an id (`gemini-4-neon-high`) and a display name (`Gemini 4 Neon (High)`).
const GEMINI_4 = /^gemini[ -]4\b/i;

export function isGemini4(model: string): boolean {
  return GEMINI_4.test(model);
}

/**
 * The names of the models that share the account's quota in a family, as agy's usage report
 * gives them; none until agy has said.
 */
export function modelsOf(account: Account, family: Family): readonly string[] {
  return account.quota.models?.[family] ?? [];
}

/**
 * Whether the account may select Gemini 4 models. `null` until agy has listed the account's
 * models (never asked, refused, signed out): that says nothing either way.
 */
export function hasGemini4(account: Account): boolean | null {
  const models = listed(account);
  return models === null ? null : models.some((model) => isGemini4(model.id));
}

export function countGemini4(accounts: readonly Account[]): number {
  return accounts.filter((account) => hasGemini4(account) === true).length;
}
