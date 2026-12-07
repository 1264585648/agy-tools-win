/**
 * [INPUT]
 * - bridge/types::AddAccountEvent, Bridge, MenuAction, RefreshEvent, Unsubscribe (POS: 后端桥接口)
 * - domain/types::AccountsSnapshot, Health, 令牌与客户端类型 (POS: 领域类型)
 * [OUTPUT]
 * - tauriBridge: 真实后端桥
 * [POS] Tauri 后端桥。把桥接口映射到 Tauri 的命令与事件，失败统一成用户能读懂的句子。
 */

import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { save } from '@tauri-apps/plugin-dialog';
import { openUrl } from '@tauri-apps/plugin-opener';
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
import type {
  AddAccountEvent,
  Bridge,
  MenuAction,
  RefreshEvent,
  TraySummary,
  Unsubscribe,
} from './types';

const GENERIC_FAILURE = '操作没有成功，请再试一次';

/** Every backend command with the arguments it takes and the answer it gives. */
interface Commands {
  health: { args: undefined; result: Health };
  accounts: { args: undefined; result: AccountsSnapshot };
  remove_accounts: { args: { emails: string[] }; result: undefined };
  set_account_meta: {
    args: { email: string; tags: string[]; note: string; country?: string };
    result: undefined;
  };
  discover_accounts: { args: undefined; result: { candidates: DiscoveredAccount[] } };
  open_client: {
    args: { target: ClientTarget; email: string | null; launch: boolean | null };
    result: ClientOpenResult;
  };
  import_accounts: { args: { emails: string[] | null }; result: { imported: string[] } };
  account_tokens: { args: { emails: string[] }; result: { tokens: AccountToken[] } };
  export_tokens: { args: { path: string; emails: string[] }; result: TokenExport };
  import_tokens: { args: { text: string }; result: { results: TokenImportResult[] } };
  start_refresh: { args: { force: boolean; email: string | null }; result: undefined };
  start_add_account: { args: undefined; result: undefined };
  submit_auth_code: { args: { code: string }; result: undefined };
  cancel_add_account: { args: undefined; result: undefined };
  check_account_country: { args: { email: string }; result: undefined };
  quit_app: { args: undefined; result: undefined };
  show_main: { args: undefined; result: undefined };
  update_tray: { args: { summary: TraySummary }; result: undefined };
  check_update: { args: undefined; result: ReleaseUpdate | null };
  prepare_update: { args: { info: ReleaseUpdate }; result: string };
  apply_update: { args: undefined; result: undefined };
}

type CallArgs<K extends keyof Commands> = Commands[K]['args'] extends undefined
  ? []
  : [args: Commands[K]['args']];

/** Backend failures are already sentences for the user. */
async function call<K extends keyof Commands>(
  command: K,
  ...args: CallArgs<K>
): Promise<Commands[K]['result']> {
  try {
    return await invoke<Commands[K]['result']>(command, args[0]);
  } catch (error) {
    const message = typeof error === 'string' && error !== '' ? error : GENERIC_FAILURE;
    throw new Error(message, { cause: error });
  }
}

/** Every event the backend emits, with its payload. */
interface Events {
  refresh: RefreshEvent;
  'add-account': AddAccountEvent;
  menu: MenuAction;
  'tray-sync': null;
  'country-detected': { email: string; country: string };
}

function subscribe<K extends keyof Events>(
  name: K,
  handler: (payload: Events[K]) => void,
): Unsubscribe {
  const ready = listen<Events[K]>(name, (event) => {
    handler(event.payload);
  });
  return () => {
    void ready.then((unlisten) => {
      unlisten();
    });
  };
}

export const tauriBridge: Bridge = {
  health: () => call('health'),
  accounts: () => call('accounts'),
  removeAccounts: async (emails) => {
    await call('remove_accounts', { emails });
  },
  setAccountMeta: async (email, tags, note, country) => {
    await call('set_account_meta', { email, tags, note, ...(country !== undefined ? { country } : {}) });
  },
  discoverAccounts: async () => (await call('discover_accounts')).candidates,
  importAccounts: async (emails) => (await call('import_accounts', { emails })).imported,
  accountTokens: async (emails) => (await call('account_tokens', { emails })).tokens,
  exportTokens: async (emails) => {
    const stamp = new Date().toISOString().slice(0, 10);
    const path = await save({
      defaultPath: `agy-refresh-tokens-${stamp}.json`,
      filters: [
        { name: 'JSON（Antigravity Tools 兼容）', extensions: ['json'] },
        { name: '纯文本 RT（每行一个）', extensions: ['txt'] },
      ],
    });
    if (typeof path !== 'string' || path === '') return null;
    return call('export_tokens', { path, emails });
  },
  importTokens: async (text) => (await call('import_tokens', { text })).results,
  openClient: (target, email, launch) =>
    call('open_client', { target, email: email ?? null, launch: launch ?? null }),
  openUrl: (url) => openUrl(url),
  checkAccountCountry: (email) => call('check_account_country', { email }),

  startRefresh: (force, email) => call('start_refresh', { force, email: email ?? null }),
  startAddAccount: () => call('start_add_account'),
  submitAuthCode: (code) => call('submit_auth_code', { code }),
  cancelAddAccount: () => call('cancel_add_account'),

  quit: () => call('quit_app'),
  showMain: () => call('show_main'),
  updateTray: (summary) => call('update_tray', { summary }),
  checkUpdate: () => call('check_update'),
  prepareUpdate: (info) => call('prepare_update', { info }),
  applyUpdate: () => call('apply_update'),

  onRefresh: (handler) => subscribe('refresh', handler),
  onTraySync: (handler) => subscribe('tray-sync', () => {
    handler();
  }),
  onAddAccount: (handler) => subscribe('add-account', handler),
  onMenu: (handler) => subscribe('menu', handler),
  onCountryDetected: (handler) => subscribe('country-detected', handler),
};
