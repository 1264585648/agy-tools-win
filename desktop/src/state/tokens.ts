/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - domain/types::TokenImportResult (POS: 领域类型)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - maskToken: 遮住令牌中间部分
 * - copyText: 复制到剪贴板并提示
 * - exportTokens: 选择位置并导出刷新令牌
 * - importTokens: 从粘贴的令牌导入账号
 * [POS] 刷新令牌（RT）操作。查看时遮挡、复制、导出与导入，结果用提示条告诉用户。
 */

import { getBridge } from '../bridge';
import type { TokenImportResult } from '../domain/types';
import { useAccounts } from './accounts';
import { errorMessage, useUi } from './ui';

/** Enough of the token to recognise it, not enough to use it. */
export function maskToken(token: string): string {
  if (token.length <= 14) return '•'.repeat(token.length);
  return `${token.slice(0, 8)}${'•'.repeat(12)}${token.slice(-6)}`;
}

const TOKEN_PATTERN = /1\/\/[A-Za-z0-9_-]{20,}/g;

/** Counts distinct Google refresh tokens present in pasted text or loaded file contents. */
export function countTokensInText(text: string): number {
  const matches = text.match(TOKEN_PATTERN);
  return matches ? new Set(matches).size : 0;
}

export async function copyText(text: string, what: string): Promise<boolean> {
  const ui = useUi.getState();
  try {
    await navigator.clipboard.writeText(text);
    ui.notify(`已复制${what}`, 'success');
    return true;
  } catch {
    ui.notify('复制没有成功，请手动选中后复制', 'error');
    return false;
  }
}

export function formatTokensJson(tokens: readonly { email: string; refresh_token: string }[]): string {
  return JSON.stringify(
    tokens.map(({ email, refresh_token }) => ({ email, refresh_token })),
    null,
    2,
  );
}

/** Copies the tokens of `emails` (every account when empty) as one-per-line RT or full JSON. */
export async function copyTokens(
  emails: readonly string[],
  format: 'lines' | 'json',
): Promise<boolean> {
  const ui = useUi.getState();
  try {
    const tokens = await getBridge().accountTokens([...emails]);
    if (tokens.length === 0) {
      ui.notify('所选账号没有可复制的刷新令牌', 'error');
      return false;
    }
    const payload =
      format === 'json'
        ? formatTokensJson(tokens)
        : tokens.map((token) => token.refresh_token).join('\n');
    const what =
      format === 'json'
        ? ` ${String(tokens.length)} 个账号的完整 JSON`
        : ` ${String(tokens.length)} 个账号的 RT（每行一个）`;
    return await copyText(payload, what);
  } catch (error) {
    ui.notify(errorMessage(error), 'error');
    return false;
  }
}

/** Exports the tokens of `emails` (every account when empty); true once a file was written. */
export async function exportTokens(emails: readonly string[]): Promise<boolean> {
  const ui = useUi.getState();
  try {
    const written = await getBridge().exportTokens([...emails]);
    if (written === null) return false;
    ui.notify(`已导出 ${String(written.exported)} 个账号的 RT 到 ${written.path}`, 'success');
    return true;
  } catch (error) {
    ui.notify(errorMessage(error), 'error');
    return false;
  }
}

/** Adds accounts from pasted tokens; answers each token's outcome (empty on failure). */
export async function importTokens(text: string): Promise<TokenImportResult[]> {
  const ui = useUi.getState();
  try {
    const results = await getBridge().importTokens(text);
    const added = results.filter((result) => result.error === '');
    if (added.length > 0) {
      await useAccounts.getState().reload();
      void useAccounts.getState().refreshQuota(true);
    }
    const failed = results.length - added.length;
    const summary =
      failed > 0
        ? `导入 ${String(added.length)} 个账号，${String(failed)} 个令牌无法使用`
        : `已导入 ${String(added.length)} 个账号`;
    ui.notify(summary, failed > 0 ? 'error' : 'success');
    return results;
  } catch (error) {
    ui.notify(errorMessage(error), 'error');
    // An import cut short may still have saved some accounts.
    await useAccounts.getState().reload();
    return [];
  }
}
