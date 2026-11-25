/**
 * Which accounts can use Gemini 4 Neon and Gemini 4 Carbon. Every account now gets Gemini 4
 * Hydrogen, so only Neon and Carbon distinguish higher-tier accounts in the model catalog.
 *
 * [INPUT]
 * - domain/catalog::listed (POS: 账号模型清单判定)
 * - domain/types::Account, Family (POS: 领域类型)
 * [OUTPUT]
 * - isGemini4 / hasGemini4 / countGemini4: 模型、账号、账号数的 Gemini 4 Neon/Carbon 判定
 * - modelsOf: 从额度分组名取出模型名
 * [POS] Gemini 4 Neon, Gemini 4 Carbon 支持判定。由账号的模型清单判断是否同时支持
 *       Gemini 4 Neon 与 Gemini 4 Carbon；清单未知时回答 null。
 */

import { listed } from './catalog';
import type { Account, Family } from './types';

// Match both ids (`gemini-4-neon-high`) and display names (`Gemini 4 Neon (High)`).
const GEMINI_4_NEON = /^gemini[ -]4[ -]neon\b/i;
const GEMINI_4_CARBON = /^gemini[ -]4[ -]carbon\b/i;

export function isGemini4(model: string): boolean {
  return GEMINI_4_NEON.test(model) || GEMINI_4_CARBON.test(model);
}

/**
 * The names of the models that share the account's quota in a family, as agy's usage report
 * gives them; none until agy has said.
 */
export function modelsOf(account: Account, family: Family): readonly string[] {
  return account.quota.models?.[family] ?? [];
}

/**
 * Whether the account may select both Gemini 4 Neon and Gemini 4 Carbon. `null` until agy has
 * listed the account's models (never asked, refused, signed out): that says nothing either way.
 */
export function hasGemini4(account: Account): boolean | null {
  const models = listed(account);
  if (models === null) return null;
  return (
    models.some((model) => GEMINI_4_NEON.test(model.id)) &&
    models.some((model) => GEMINI_4_CARBON.test(model.id))
  );
}

export function countGemini4(accounts: readonly Account[]): number {
  return accounts.filter((account) => hasGemini4(account) === true).length;
}
