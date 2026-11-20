// Which accounts can use the Gemini 4 models. What an account may use is not the same for
// every account, so it is read from the models agy lists for that account alone.

import type { Account, Family } from './types';

const GEMINI_4 = /^gemini 4\b/i;

export function isGemini4(model: string): boolean {
  return GEMINI_4.test(model);
}

/** The models the account may use in a family, as agy names them; none until agy has said. */
export function modelsOf(account: Account, family: Family): readonly string[] {
  return account.quota.models?.[family] ?? [];
}

/**
 * Whether agy lists Gemini 4 models for the account. `null` while agy has listed no Gemini
 * models for it at all (never asked, refused, signed out): that says nothing either way.
 */
export function hasGemini4(account: Account): boolean | null {
  const listed = modelsOf(account, 'gemini');
  return listed.length === 0 ? null : listed.some(isGemini4);
}

export function countGemini4(accounts: readonly Account[]): number {
  return accounts.filter((account) => hasGemini4(account) === true).length;
}
