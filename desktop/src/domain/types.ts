// Shapes of what the Python core reports (`agy-core`), plus the app's own session model.

export const AUTO = 'auto';

export type Family = 'gemini' | 'claude';
export type QuotaKey = 'gw' | 'g5' | 'cw' | 'c5';

export type QuotaState =
  | 'unknown'
  | 'ok'
  | 'no_keychain'
  | 'ineligible'
  | 'unsupported_region'
  | 'parse_err'
  | 'auth_failed'
  | 'timeout'
  | 'error';

export interface Bucket {
  /** Share of the allowance still available, 0-100; negative when unknown. */
  pct: number;
  /** When the window resets, as an ISO timestamp. */
  reset: string;
}

export interface Quota {
  state: QuotaState;
  checked_at?: number;
  buckets?: Partial<Record<QuotaKey, Bucket>>;
  /** Seconds the numbers above are older than the newest (failed) attempt. */
  stale_for?: number;
  failure?: QuotaState;
}

export interface Account {
  email: string;
  auth_method: string;
  has_login: boolean;
  in_rotation: boolean;
  quota: Quota;
}

/** The models drawing from each family's quota, by their names in agy's own usage report. */
export type ModelGroups = Partial<Record<Family, string[]>>;

export interface AccountsSnapshot {
  slot_email: string | null;
  accounts: Account[];
  groups: ModelGroups;
}

export interface Model {
  id: string;
  name: string;
}

export interface Health {
  agy_installed: boolean;
  hook_problem: string | null;
  recovered_login: boolean;
}

export type SessionState = 'starting' | 'running' | 'switching' | 'exhausted' | 'failed';

export interface SessionStatus {
  mode: 'pinned' | 'auto';
  model: string;
  account: string;
  state: SessionState;
  conversation_id: string;
  message: string;
  updated_at: number;
}

export interface Session {
  id: string;
  title: string;
  cwd: string;
  /** What was asked for: `auto` or an account's e-mail. */
  account: string;
  /** A model id; empty for agy's default. */
  model: string;
  status: SessionStatus | null;
  /** Set once the process has ended; `null` when it left no exit code. */
  exitCode?: number | null;
}

export interface SessionRequest {
  account: string;
  model: string;
  cwd: string;
  resume: string;
  cols: number;
  rows: number;
}
