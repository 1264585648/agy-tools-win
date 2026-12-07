/**
 * Shapes of what the Python core reports (`agy-core`).
 *
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - Account / Quota / Bucket / Model / 客户端 / 令牌 等类型
 * [POS] 领域类型。账号、额度、模型、客户端、刷新令牌与健康检查的数据形状，与核心的 JSON 一致。
 */

export type Family = 'gemini' | 'claude';
export type QuotaKey = 'gw' | 'g5' | 'cw' | 'c5';

export type QuotaState =
  | 'unknown'
  | 'ok'
  | 'no_keychain'
  | 'banned'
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

/** The models of each family, by their names in agy's own usage report. */
export type ModelGroups = Partial<Record<Family, string[]>>;

export interface Quota {
  state: QuotaState;
  checked_at?: number;
  buckets?: Partial<Record<QuotaKey, Bucket>>;
  /** The models this account may use; absent until agy has listed them for it. */
  models?: ModelGroups;
  /** Seconds the numbers above are older than the newest (failed) attempt. */
  stale_for?: number;
  failure?: QuotaState;
  failures?: number;
  /** Verification URL returned by Google when an account is ineligible pending verification. */
  verify_url?: string;
}

export interface TierInfo {
  id: string;
  name: string;
}

export interface Account {
  email: string;
  auth_method: string;
  has_login: boolean;
  in_rotation: boolean;
  quota: Quota;
  tier?: TierInfo;
  region_code?: string;
  default_model?: string;
  /** The models agy lets this account select; absent until agy has listed them for it. */
  available_models?: Model[];
  /** The user's own labels for the account. */
  tags?: string[];
  note?: string;
  /** Account's Google Policy country/region recorded by the user (e.g. `US`, `JP`). */
  country?: string;
}

export type ClientTarget = 'classic' | 'ide' | 'acp';

/** Status of one installed Antigravity client target (desktop, IDE, or ACP plugin). */
export interface ClientStatus {
  installed: boolean;
  running: boolean;
  /** The account it is signed in as; "" when unknown. */
  email: string;
  target?: ClientTarget;
  version?: string;
  exe?: string;
  data_dir?: string;
}

export interface ClientsStatus {
  classic: ClientStatus;
  ide: ClientStatus;
  acp: ClientStatus;
}

export interface AccountsSnapshot {
  slot_email: string | null;
  accounts: Account[];
  clients?: ClientsStatus;
}

/** What opening or switching a desktop/IDE/ACP client did. */
export interface ClientOpenResult {
  target: ClientTarget;
  /** False when it was already running (either left alone or hot-switched in place). */
  started: boolean;
  /** Whether the client was switched to another account. */
  switched: boolean;
  /** True when the switch succeeded by restarting only language_server / acp_server. */
  hot_switched?: boolean;
  email?: string;
  running?: boolean;
}

/** A login found elsewhere on this machine (agy itself, Antigravity Tools …). */
export interface DiscoveredAccount {
  email: string;
  /** `new`: can be imported; `in_pool`: already an account here; `blocked`: see `reason`. */
  status: 'new' | 'in_pool' | 'blocked';
  reason: string;
  tier: string;
  sources: string[];
  locations: string[];
}

/** One account's refresh token (RT), read only when the user asks to see or export it. */
export interface AccountToken {
  email: string;
  refresh_token: string;
  auth_method: string;
}

/** Where an export of refresh tokens was written. */
export interface TokenExport {
  exported: number;
  path: string;
}

/** What became of one pasted refresh token. */
export interface TokenImportResult {
  /** The token's last characters, to tell which one failed. */
  token_hint: string;
  email: string;
  is_new: boolean;
  /** Empty when it was imported. */
  error: string;
}

export interface Model {
  id: string;
  name: string;
  tag?: string;
}

export interface Health {
  agy_installed: boolean;
  hook_problem: string | null;
  recovered_login: boolean;
}

