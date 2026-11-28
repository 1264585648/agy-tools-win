/**
 * Everything the interface needs from outside the webview. The real implementation talks to
 * the Rust backend; a simulated one backs browser previews and tests.
 *
 * [INPUT]
 * - domain/types::AccountsSnapshot, Health, SessionRequest, SessionStatus (POS: 领域类型)
 * [OUTPUT]
 * - Bridge: 后端桥接口
 * - RefreshEvent / AddAccountEvent / MenuAction / Unsubscribe: 事件与订阅类型
 * [POS] 后端桥接口。前端对后端的全部要求：命令、流式事件与订阅；真实桥与模拟桥都实现它。
 */

import type {
  AccountsSnapshot,
  ClientOpenResult,
  ClientTarget,
  DiscoveredAccount,
  Health,
  RecentConversation,
  SessionRequest,
  SessionStatus,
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
  | { event: 'added'; email: string; is_new: boolean; auth_method: string }
  | { event: 'error'; message: string }
  | { event: 'cancelled' }
  | { event: 'exit'; code: number | null };

export type MenuAction =
  | 'accounts'
  | 'quit'
  | 'new-session'
  | 'close-session'
  | 'previous-session'
  | 'next-session'
  | 'refresh-quota'
  | 'open-update';

export interface TraySummary {
  slot_label: string;
  lines: string[];
  update_label?: string;
}

export interface Bridge {
  health: () => Promise<Health>;
  installHook: () => Promise<void>;
  accounts: () => Promise<AccountsSnapshot>;
  conversations: () => Promise<RecentConversation[]>;
  setRotation: (email: string, enabled: boolean) => Promise<void>;
  removeAccount: (email: string) => Promise<void>;
  /** Logins found on this machine that could join the pool. */
  discoverAccounts: () => Promise<DiscoveredAccount[]>;
  /** Imports the given new candidates (all of them for `null`); answers who was imported. */
  importAccounts: (emails: string[] | null) => Promise<string[]>;
  /** Opens or switches Antigravity desktop (`classic`), Antigravity IDE (`ide`), or plugin (`acp`). */
  openClient: (target: ClientTarget, email?: string) => Promise<ClientOpenResult>;
  defaultDirectory: () => Promise<string>;
  pickDirectory: (start: string) => Promise<string | null>;
  openUrl: (url: string) => Promise<void>;

  /** Progress arrives through `onRefresh`; the promise settles once the run has started. */
  startRefresh: (force: boolean, email?: string) => Promise<void>;
  /** Progress arrives through `onAddAccount`. */
  startAddAccount: () => Promise<void>;
  submitAuthCode: (code: string) => Promise<void>;
  cancelAddAccount: () => Promise<void>;

  /** Resolves with the session id once the terminal is running; `onOutput` gets its bytes. */
  createSession: (request: SessionRequest, onOutput: (bytes: Uint8Array) => void) => Promise<string>;
  writeSession: (id: string, data: string) => void;
  resizeSession: (id: string, cols: number, rows: number) => void;
  closeSession: (id: string) => void;
  runningSessions: () => Promise<number>;
  quit: () => Promise<void>;
  showMain?: () => Promise<void>;
  updateTray: (summary: TraySummary) => Promise<void>;
  checkUpdate: () => Promise<ReleaseUpdate | null>;
  prepareUpdate: (info: ReleaseUpdate) => Promise<string>;
  applyUpdate: () => Promise<void>;

  onRefresh: (handler: (event: RefreshEvent) => void) => Unsubscribe;
  onTraySync?: (handler: () => void) => Unsubscribe;
  onAddAccount: (handler: (event: AddAccountEvent) => void) => Unsubscribe;
  onSessionStatus: (handler: (id: string, status: SessionStatus) => void) => Unsubscribe;
  onSessionExit: (handler: (id: string, code: number | null) => void) => Unsubscribe;
  onMenu: (handler: (action: MenuAction) => void) => Unsubscribe;
  /** The window (or the app) was asked to close while sessions are still running. */
  onCloseRequested: (handler: () => void) => Unsubscribe;
}
