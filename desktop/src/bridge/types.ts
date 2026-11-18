// Everything the interface needs from outside the webview. The real implementation talks to
// the Rust backend; a simulated one backs browser previews and tests.

import type {
  AccountsSnapshot,
  Health,
  Model,
  SessionRequest,
  SessionStatus,
} from '../domain/types';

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
  | 'refresh-quota';

export interface Bridge {
  health: () => Promise<Health>;
  installHook: () => Promise<void>;
  accounts: () => Promise<AccountsSnapshot>;
  models: () => Promise<Model[]>;
  setRotation: (email: string, enabled: boolean) => Promise<void>;
  removeAccount: (email: string) => Promise<void>;
  defaultDirectory: () => Promise<string>;
  pickDirectory: (start: string) => Promise<string | null>;
  openUrl: (url: string) => Promise<void>;

  /** Progress arrives through `onRefresh`; the promise settles once the run has started. */
  startRefresh: (force: boolean) => Promise<void>;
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

  onRefresh: (handler: (event: RefreshEvent) => void) => Unsubscribe;
  onAddAccount: (handler: (event: AddAccountEvent) => void) => Unsubscribe;
  onSessionStatus: (handler: (id: string, status: SessionStatus) => void) => Unsubscribe;
  onSessionExit: (handler: (id: string, code: number | null) => void) => Unsubscribe;
  onMenu: (handler: (action: MenuAction) => void) => Unsubscribe;
  /** The window (or the app) was asked to close while sessions are still running. */
  onCloseRequested: (handler: () => void) => Unsubscribe;
}
