/**
 * Everything the interface needs from outside the webview. The real implementation talks to
 * the Rust backend; a simulated one backs browser previews and tests.
 *
 * [INPUT]
 * - domain/types::AccountsSnapshot, Health, 令牌与客户端类型 (POS: 领域类型)
 * [OUTPUT]
 * - Bridge: 后端桥接口
 * - RefreshEvent / AddAccountEvent / MenuAction / Unsubscribe: 事件与订阅类型
 * [POS] 后端桥接口。前端对后端的全部要求：命令、流式事件与订阅；真实桥与模拟桥都实现它。
 */

import type {
  AccountToken,
  AccountsSnapshot,
  ClientOpenResult,
  ClientTarget,
  DiscoveredAccount,
  Health,
  TokenExport,
  TokenImportResult,
} from '../domain/types';
import type { ReleaseUpdate } from '../domain/updateCheck';

export type Unsubscribe = () => void;

export type RefreshEvent =
  | { event: 'progress'; position: number; total: number; email: string }
  | { event: 'done' }
  | { event: 'yielded' }
  | { event: 'exit'; code: number | null };

export type AddAccountEvent =
  | { event: 'waiting' }
  | { event: 'url'; url: string; expires_in: number }
  | { event: 'rejected'; message: string }
  | { event: 'added'; email: string; is_new: boolean; auth_method: string }
  | { event: 'error'; message: string }
  | { event: 'cancelled' }
  | { event: 'exit'; code: number | null };

export type MenuAction =
  | 'accounts'
  | 'quit'
  | 'refresh-quota'
  | 'open-update';

export interface TraySummary {
  slot_label: string;
  lines: string[];
  update_label?: string;
}

export interface Bridge {
  health: () => Promise<Health>;
  accounts: () => Promise<AccountsSnapshot>;
  /** Removes the accounts from the manager (their saved logins and notes too). */
  removeAccounts: (emails: string[]) => Promise<void>;
  /** Replaces an account's tags, note, and optional Policy country. */
  setAccountMeta: (email: string, tags: string[], note: string, country?: string) => Promise<void>;
  /** Logins found on this machine that could join the pool. */
  discoverAccounts: () => Promise<DiscoveredAccount[]>;
  /** Imports the given new candidates (all of them for `null`); answers who was imported. */
  importAccounts: (emails: string[] | null) => Promise<string[]>;
  /** Refresh tokens of `emails` (of every account when empty); read only on request. */
  accountTokens: (emails: string[]) => Promise<AccountToken[]>;
  /** Asks where to save, then writes the tokens of `emails` (every account when empty);
   * `null` when the user cancelled the save dialog. */
  exportTokens: (emails: string[]) => Promise<TokenExport | null>;
  /** Adds accounts from pasted refresh tokens (plain lines or an exported JSON). */
  importTokens: (text: string) => Promise<TokenImportResult[]>;
  /** Opens or switches Antigravity desktop (`classic`), Antigravity IDE (`ide`), or plugin (`acp`). */
  /** With `launch: false`, a client that is not running is switched but not started. */
  openClient: (target: ClientTarget, email?: string, launch?: boolean) => Promise<ClientOpenResult>;
  openUrl: (url: string) => Promise<void>;
  /** Manual-trigger Policy country check in a child WebView2 window. */
  checkAccountCountry?: (email: string) => Promise<void>;

  /** Progress arrives through `onRefresh`; the promise settles once the run has started. */
  startRefresh: (force: boolean, email?: string) => Promise<void>;
  /** Progress arrives through `onAddAccount`. */
  startAddAccount: () => Promise<void>;
  submitAuthCode: (code: string) => Promise<void>;
  cancelAddAccount: () => Promise<void>;

  quit: () => Promise<void>;
  showMain?: () => Promise<void>;
  updateTray: (summary: TraySummary) => Promise<void>;
  checkUpdate: () => Promise<ReleaseUpdate | null>;
  prepareUpdate: (info: ReleaseUpdate) => Promise<string>;
  applyUpdate: () => Promise<void>;

  onRefresh: (handler: (event: RefreshEvent) => void) => Unsubscribe;
  onTraySync?: (handler: () => void) => Unsubscribe;
  onAddAccount: (handler: (event: AddAccountEvent) => void) => Unsubscribe;
  onMenu: (handler: (action: MenuAction) => void) => Unsubscribe;
  onCountryDetected?: (handler: (event: { email: string; country: string }) => void) => Unsubscribe;
}
